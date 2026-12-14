"""ReplayDesk WSGI web service, durable queue and supervised local worker."""
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server
import engine
import refund_review
import studio

ROOT = Path(__file__).parent
DB = Path(os.getenv("REPLAY_DB", str(ROOT / "data" / "replaydesk.db")))
BOOT = threading.Event()
WORKER_HEARTBEAT = 0.0

@contextmanager
def connection():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, request_key TEXT UNIQUE,
            spec TEXT, state TEXT, created REAL, started REAL, ended REAL, attempt INTEGER DEFAULT 0,
            owner TEXT, report TEXT)""")
        db.execute("CREATE INDEX IF NOT EXISTS queue ON runs(state,created)")
        db.execute("CREATE TABLE IF NOT EXISTS audit(id TEXT, at REAL, event TEXT)")
        refund_review.initialize(db)
        db.execute("CREATE TABLE IF NOT EXISTS quota(day TEXT, actor TEXT, n INTEGER, PRIMARY KEY(day,actor))")
        studio.initialize(db)

def audit(db, rid, event):
    db.execute("INSERT INTO audit VALUES(?,?,?)",(rid,time.time(),event))

def enqueue(spec,key,actor):
    encoded = json.dumps(spec,sort_keys=True)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM runs WHERE request_key=?", (key,)).fetchone()
        if old:
            if old["spec"] != encoded:
                raise ValueError("Request key already used for different inputs")
            return old["id"]
        if db.execute("SELECT count(*) FROM runs WHERE state IN ('queued','running')").fetchone()[0] >= 20:
            raise OverflowError("Queue is full")
        day = datetime.now(timezone.utc).date().isoformat()
        limits = [(actor,100)]
        if spec["mode"] == "model":
            limits.append(("all-model-pairs",int(os.getenv("REPLAY_DAILY_MODEL_PAIRS","10"))))
        for identity,limit in limits:
            db.execute("INSERT INTO quota VALUES(?,?,1) ON CONFLICT(day,actor) DO UPDATE SET n=n+1",(day,identity))
            if db.execute("SELECT n FROM quota WHERE day=? AND actor=?",(day,identity)).fetchone()[0] > limit:
                raise OverflowError("Daily run allowance reached")
        rid = uuid.uuid4().hex
        db.execute("INSERT INTO runs(id,request_key,spec,state,created) VALUES(?,?,?,'queued',?)",
                   (rid,key,encoded,time.time()))
        audit(db,rid,"Queued")
    BOOT.set()
    return rid

def work_one():
    owner = uuid.uuid4().hex
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        stale = db.execute("SELECT id,attempt FROM runs WHERE state='running' AND started<?",
                           (time.time()-240,)).fetchall()
        for row in stale:
            state = "queued" if row["attempt"] < 2 else "interrupted"
            db.execute("UPDATE runs SET state=?,owner=NULL WHERE id=?", (state,row["id"]))
            audit(db,row["id"],"Worker lease expired; " + state)
        job = db.execute("SELECT * FROM runs WHERE state='queued' ORDER BY created LIMIT 1").fetchone()
        if not job:
            return False
        rid = job["id"]
        db.execute("UPDATE runs SET state='running',owner=?,attempt=attempt+1,started=? WHERE id=?",
                   (owner,time.time(),rid))
        audit(db,rid,"Started clean paired trial")
    try:
        report = engine.compare(json.loads(job["spec"]))
    except Exception as exc:
        with connection() as db:
            update = db.execute(
                "UPDATE runs SET state='interrupted',ended=? WHERE id=? AND owner=? AND state='running'",
                (time.time(), rid, owner))
            if update.rowcount:
                audit(db, rid, "Trial failed; release held (" + type(exc).__name__ + ")")
        return True
    with connection() as db:
        update = db.execute("UPDATE runs SET state='done',report=?,ended=? WHERE id=? AND owner=? AND state='running'",
                            (json.dumps(report),time.time(),rid,owner))
        if update.rowcount:
            audit(db,rid,"Completed: "+report["verdict"])
    return True

def worker():
    global WORKER_HEARTBEAT
    while True:
        try:
            worked = work_one()
            WORKER_HEARTBEAT = time.monotonic()
            if worked:
                continue
        except Exception as exc:
            print("Worker issue:",type(exc).__name__,flush=True)
        BOOT.wait(1)
        BOOT.clear()

def model_ready():
    return bool(os.getenv("OPENAI_API_KEY") and os.getenv("REPLAY_OPERATOR_TOKEN"))

def application(env,start):
    def send(code,data,mime="application/json",extra=()):
        raw = data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        start(code,[("Content-Type",mime),("Content-Length",str(len(raw))),("Cache-Control","no-store"),
                    ("X-Content-Type-Options","nosniff"),("Referrer-Policy","no-referrer"),
                    ("Content-Security-Policy","default-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")]+list(extra))
        return [raw]
    path,method = env["PATH_INFO"],env["REQUEST_METHOD"]
    try:
        if path.startswith("/api/studio/"):
            return studio.api(env, send, connection)
        if method == "GET" and path in ("/studio", "/studio.js", "/studio.css"):
            file, mime = {"/studio": ("studio.html", "text/html; charset=utf-8"),
                          "/studio.js": ("studio.js", "text/javascript; charset=utf-8"),
                          "/studio.css": ("studio.css", "text/css; charset=utf-8")}[path]
            return send("200 OK", (ROOT / "web" / file).read_bytes(), mime)
        if path.startswith("/api/reviews"):
            return refund_review.api(env, send, connection)
        if method == "GET" and path in ("/workspace", "/workspace.js", "/workspace.css"):
            name, mime = {"/workspace": ("workspace.html", "text/html; charset=utf-8"),
                          "/workspace.js": ("workspace.js", "text/javascript"),
                          "/workspace.css": ("workspace.css", "text/css")}[path]
            return send("200 OK", (ROOT / "web" / name).read_bytes(), mime)
        if method == "GET" and path in ("/","/app.js","/style.css","/order-audit.js","/published-cases.js","/case-desk.js"):
            file,mime = {"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript"),
                         "/style.css":("style.css","text/css")}.get(path,(path[1:],"text/javascript"))
            return send("200 OK",(ROOT/"web"/file).read_bytes(),mime)
        if method == "GET" and path == "/example":
            return send("200 OK",(ROOT/"web"/"example.json").read_bytes())
        if method == "GET" and path == "/health":
            try:
                with connection() as db:
                    db.execute("SELECT id FROM runs LIMIT 1").fetchone()
                    db.execute("SELECT id FROM reviews LIMIT 1").fetchone()
                    db.execute("SELECT id FROM studio_runs LIMIT 1").fetchone()
            except sqlite3.Error:
                return send("503 Service Unavailable", {"build": engine.BUILD, "status": "database unavailable"})
            age = time.monotonic() - WORKER_HEARTBEAT
            ready = WORKER_HEARTBEAT > 0 and age < 240
            return send("200 OK" if ready else "503 Service Unavailable",
                        {"build": engine.BUILD, "status": "ready" if ready else "worker unavailable",
                         "worker_heartbeat_age_seconds": round(age, 1) if WORKER_HEARTBEAT else None})
        if method == "GET" and path in ("/version","/api/config"):
            with connection() as db:
                db.execute("SELECT 1").fetchone()
            return send("200 OK",dict(build=engine.BUILD,model_ready=model_ready(),
                                      scenarios=engine.SCENARIOS,versions=engine.VERSIONS))
        if method == "POST" and path == "/runs":
            if env.get("CONTENT_TYPE","").split(";")[0] != "application/json":
                return send("415 Unsupported Media Type",{"error":"Use JSON."})
            size = int(env.get("CONTENT_LENGTH") or "0")
            if not 0 < size <= 4096:
                return send("413 Payload Too Large",{"error":"Request is empty or too large."})
            spec = engine.validate(json.loads(env["wsgi.input"].read(size)))
            if spec["mode"] == "model":
                token = env.get("HTTP_AUTHORIZATION","")
                if not model_ready() or not hmac.compare_digest(token.encode(),("Bearer "+os.getenv("REPLAY_OPERATOR_TOKEN","")).encode()):
                    return send("403 Forbidden",{"error":"Live mode requires a configured operator token."})
            key = env.get("HTTP_IDEMPOTENCY_KEY",uuid.uuid4().hex)
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}",key):
                raise ValueError("Invalid request key")
            actor = hashlib.sha256(env.get("REMOTE_ADDR","local").encode()).hexdigest()
            rid = enqueue(spec, actor+":"+key,actor)
            return send("202 Accepted",{"id":rid})
        if method=="GET" and path=="/api/metrics":
            with connection() as db:
                counts=dict(db.execute("SELECT state,count(*) FROM runs GROUP BY state"))
                verdicts=dict(db.execute("SELECT json_extract(report,'$.verdict'),count(*) FROM runs WHERE state='done' GROUP BY 1"))
                oldest=db.execute("SELECT min(created) FROM runs WHERE state='queued'").fetchone()[0]
            return send("200 OK",dict(states=counts,verdicts=verdicts,oldest_queue_seconds=round(time.time()-oldest,1) if oldest else 0))
        match = re.fullmatch(r"/runs/([a-f0-9]{32})(/report)?",path)
        if method=="GET" and match:
            with connection() as db:
                row=db.execute("SELECT * FROM runs WHERE id=?",(match[1],)).fetchone()
                if row:
                    events=[dict(r) for r in db.execute("SELECT at,event FROM audit WHERE id=? ORDER BY rowid",(match[1],))]
                    data=dict(id=row["id"],state=row["state"],attempt=row["attempt"],created=row["created"],
                              audit=events,report=json.loads(row["report"]) if row["report"] else None)
                    if row["state"]=="interrupted":
                        data["verdict"]="HOLD"
                    return send("200 OK",data,extra=[("Content-Disposition",'attachment; filename="replay-report.json"')] if match[2] else [])
        return send("404 Not Found",{"error":"Resource not found"})
    except (ValueError,UnicodeError) as exc:
        return send("400 Bad Request",{"error":str(exc)[:160]})
    except OverflowError as exc:
        return send("429 Too Many Requests",{"error":str(exc)})
    except Exception as exc:
        print("HTTP issue:",type(exc).__name__,flush=True)
        return send("500 Internal Server Error",{"error":"Request could not be completed."})

def main():
    initialize()
    threading.Thread(target=worker,daemon=True).start()
    host,port=os.getenv("HOST","127.0.0.1"),int(os.getenv("PORT","8765"))
    print(f"ReplayDesk listening on http://{host}:{port}",flush=True)
    try:
        from waitress import serve
    except ImportError:
        class LocalServer(ThreadingMixIn, WSGIServer):
            daemon_threads=True
        make_server(host,port,application,server_class=LocalServer).serve_forever()
    else:
        serve(application,host=host,port=port,threads=6,max_request_body_size=1048576)

if __name__=="__main__":
    main()
