"""Reproducible local diagnostics using the real WSGI entry point and SQLite worker."""
import io
import json
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path
import app
from gate import suite

def call(path, method="GET", payload=None, **headers):
    raw=json.dumps(payload or {}).encode()
    env={"REQUEST_METHOD":method,"PATH_INFO":path,"CONTENT_TYPE":"application/json",
         "CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw),"REMOTE_ADDR":"diagnostics",**headers}
    status=[]
    data=b"".join(app.application(env,lambda c,h:status.append(c)))
    assert status[0].startswith(("200","202")), (status,data)
    return json.loads(data)

def benchmark():
    with app.connection() as db:
        db.executemany("INSERT INTO runs(id,state,created) VALUES(?,?,?)",
                       [(str(i),"done" if i<12000 else "queued",i) for i in range(12020)])
        q="SELECT id FROM runs {index} WHERE state='queued' ORDER BY created LIMIT 1"
        results={}
        for label,index in (("scan","NOT INDEXED"),("indexed","INDEXED BY queue")):
            query=q.format(index=index)
            results[label]={"plan":[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+query)],"samples_ms":[]}
        for i in range(60):
            for label in (("scan","indexed") if i%2==0 else ("indexed","scan")):
                query=q.format(index="NOT INDEXED" if label=="scan" else "INDEXED BY queue")
                t=time.perf_counter()
                assert db.execute(query).fetchone()[0]=="12000"
                results[label]["samples_ms"].append(round((time.perf_counter()-t)*1000,5))
        for r in results.values():
            r["median_ms"]=statistics.median(r["samples_ms"])
        return results

def main():
    folder=Path("evidence");folder.mkdir(exist_ok=True)
    prev=app.DB
    with tempfile.TemporaryDirectory() as d:
        app.DB=Path(d)/"evidence.db"
        app.initialize()
        try:
            rid=call("/runs","POST",{"scenario":"delayed","amount":13759},HTTP_IDEMPOTENCY_KEY="judge")["id"]
            assert call("/runs","POST",{"scenario":"delayed","amount":13759},HTTP_IDEMPOTENCY_KEY="judge")["id"]==rid
            with app.connection() as db:
                db.execute("UPDATE runs SET state='running',attempt=1,started=0 WHERE id=?",(rid,))
                app.audit(db,rid,"Diagnostic injected an expired worker lease")
            app.work_one()
            recovered=call("/runs/"+rid+"/report")
            assert recovered["report"]["candidate"]["total"]==27518
            (folder/"recovery.json").write_text(json.dumps(recovered,indent=2),encoding="utf-8")
            results=benchmark()
            (folder/"queue-benchmark.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
            print("Queue selection median (ms):", [(k,v["median_ms"]) for k,v in results.items()])
        finally:
            app.DB=prev
    totals={}
    for version in ("retry","policy","fixed"):
        data=suite(version,"fixture",5)
        (folder/(version+"-suite.json")).write_text(json.dumps(data,indent=2),encoding="utf-8")
        totals[version]={k:sum(r["verdict"]==k for r in data["reports"]) for k in ("PASS","BLOCK","HOLD")}
    print("Fixture comparisons:",totals)
    (folder/"summary.json").write_text(json.dumps({"fixture_comparisons":totals,
        "provider_calls":0,"benchmark_scope":"Local SQLite queue selection; 12000 completed and 20 queued rows, 60 alternating measurements per strategy."},indent=2),encoding="utf-8")

if __name__=="__main__":
    main()
