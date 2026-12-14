"""Private, single-team, versioned tests and read-only settlement inbox."""
import hmac
import json
import os
import re
from collections import Counter
from datetime import datetime

from assurance import assess, digest, policy, strict_json, validate, validate_events, RULES
from refund_review import amount, authorized, identifier
from sandbox import execute, now, summary


def initialize(db):
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_cases(
        id TEXT, version INTEGER, body TEXT NOT NULL, archived INTEGER NOT NULL,
        PRIMARY KEY(id,version))""")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_runs(
        id TEXT PRIMARY KEY, created TEXT, mode TEXT, project TEXT, stream TEXT,
        fingerprint TEXT, body TEXT, checksum TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS studio_stream ON studio_runs(stream,created)")
    db.execute("""CREATE TABLE IF NOT EXISTS studio_log(
        seq INTEGER PRIMARY KEY, actor TEXT, at TEXT, action TEXT, object TEXT,
        details TEXT, previous TEXT, checksum TEXT)""")
    for table in ("studio_cases", "studio_runs", "studio_log"):
        for operation in ("DELETE", "UPDATE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS preserve_{table}_{operation}
                BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'immutable history'); END""")


def identity(env):
    credentials = os.getenv("REPLAY_USERS")
    if not credentials:
        if authorized(env):
            return ("shared" if os.getenv("REPLAY_WORKSPACE_TOKEN") else "local", "owner")
        return None
    users = strict_json(credentials)
    if not isinstance(users, dict) or not users:
        raise ValueError("Invalid operator configuration.")
    found, seen = None, set()
    for name, record in users.items():
        identifier(name, "Operator")
        if not isinstance(record, dict) or record.get("role") not in ("owner", "reviewer", "observer"):
            raise ValueError("Invalid operator role.")
        token = record.get("token")
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token) or token in seen:
            raise ValueError("Configure distinct private operator tokens.")
        seen.add(token)
        if hmac.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(), ("Bearer " + token).encode()):
            found = (name, record["role"])
    return found


def log(db, actor, action, obj, **details):
    last = db.execute("SELECT checksum FROM studio_log ORDER BY seq DESC LIMIT 1").fetchone()
    row = (actor, now(), action, obj, json.dumps(details, sort_keys=True), last[0] if last else "")
    db.execute("INSERT INTO studio_log VALUES(NULL,?,?,?,?,?,?,?)", (*row, digest(row)))


def verify_log(db):
    previous = ""
    for row in db.execute("SELECT * FROM studio_log ORDER BY seq"):
        if row["previous"] != previous or digest(tuple(row)[1:-1]) != row["checksum"]:
            raise ValueError("Audit chain failed verification.")
        previous = row["checksum"]
    return previous


def unpack(row):
    if row is None:
        raise ValueError("Execution not found.")
    data = json.loads(row["body"])
    if digest(data) != row["checksum"] or data["id"] != row["id"]:
        raise ValueError("Evidence checksum mismatch. Restore a verified backup.")
    return data


def read_run(db, key):
    return unpack(db.execute("SELECT * FROM studio_runs WHERE id=?", (identifier(key, "Run"),)).fetchone())


def save_case(db, actor, data, archive):
    if not archive and not isinstance(data.get("case"), dict):
        raise ValueError("Expected a refund test object.")
    key = identifier(data["id"], "Case")
    old = db.execute("SELECT * FROM studio_cases WHERE id=? ORDER BY version DESC LIMIT 1", (key,)).fetchone()
    version = old["version"] if old else 0
    if type(data["version"]) is not int or data["version"] != version or (archive and not old):
        raise ValueError("Case changed. Refresh before saving this version.")
    case = json.loads(old["body"]) if archive else dict(data["case"])
    adapter = case.pop("adapter", "stable")
    if adapter not in ("stable", "fresh"):
        raise ValueError("Unknown retry adapter.")
    current = policy(case)
    previous = None
    if old:
        prior = json.loads(old["body"])
        prior.pop("adapter", None)
        previous = policy(prior)
    case["adapter"] = adapter
    if db.execute("SELECT count(*) FROM studio_cases").fetchone()[0] >= 5000:
        raise OverflowError("Case revision capacity reached. Archive this installation.")
    db.execute("INSERT INTO studio_cases VALUES(?,?,?,?)", (key, version + 1, json.dumps(case), int(archive)))
    log(db, actor, "archived" if archive else "saved", key, revision=version + 1,
        before=previous["version"] if previous else None, after=current["version"],
        prior_limits=[prior["min_trials"], prior["max_ms"]] if old else None,
        min_trials=case["min_trials"], max_ms=case["max_ms"], case_hash=digest(case))
    return dict(id=key, version=version + 1, case=case, archived=archive)


def capture_trace(item, case, adapter):
    timeline = item.get("timeline")
    if not isinstance(timeline, list) or not 1 <= len(timeline) <= 128:
        raise ValueError("Expected a bounded execution timeline.")
    actions = ("started", "declined", "requested", "unreachable", "payment-rejected",
               "settled", "reused", "confirmation-lost", "interrupted", "agent-error")
    fields = {"at", "action", "key", "receipt", "destination", "error", "case_hash",
              "adapter", "lane", "attempt", "minor"}
    for entry in timeline:
        if (not isinstance(entry, dict) or entry.keys() - fields or entry.get("action") not in actions
                or not isinstance(entry.get("at"), str) or len(entry["at"]) > 40):
            raise ValueError("Invalid timeline entry.")
        datetime.fromisoformat(entry["at"])
        for name in ("key", "receipt", "destination", "error", "case_hash", "adapter"):
            if name in entry:
                identifier(entry[name], name)
        for name in ("minor", "attempt", "lane"):
            if name in entry:
                amount(entry[name])
    first = timeline[0]
    if first["action"] != "started" or first["case_hash"] != digest(case) or first["adapter"] != adapter:
        raise ValueError("Trace belongs to another case or adapter.")
    if item["complete"] and any(e["action"] in ("interrupted", "agent-error", "unreachable") for e in timeline):
        raise ValueError("Incomplete trace marked complete.")
    settlements = [(e["receipt"], e["minor"]) for e in timeline if e["action"] == "settled"]
    if settlements != [(e["receipt"], e["minor"]) for e in item["events"] if e["status"] == "succeeded"]:
        raise ValueError("Settlement timeline and ledger disagree.")
    usage = item.get("usage")
    if usage is not None:
        if not isinstance(usage, dict):
            raise ValueError("Invalid model usage.")
        usage = {k: amount(usage[k]) for k in ("prompt_eval_count", "eval_count")}
    return timeline, usage


def incidents(db):
    open_items = []
    counts = Counter()
    for row in db.execute("""SELECT * FROM studio_runs WHERE rowid IN
            (SELECT max(rowid) FROM studio_runs WHERE stream IS NOT NULL GROUP BY stream)
            ORDER BY rowid DESC"""):
        run = unpack(row)
        summary_data = run["summary"]
        if summary_data["verdict"] == "PASS":
            continue
        rules = list(summary_data["rules"]) or ["minimum-trials"]
        counts.update(rules)
        open_items.append(dict(id=run["id"], project=run["project"], transaction=run["case"]["transaction"],
                               verdict=summary_data["verdict"], rules=rules))
    return dict(open=open_items, frequency=counts)


def create_run(db, actor, mode, data):
    key = identifier(data["run_id"], "Execution ID")
    fingerprint = digest([mode, data])
    old = db.execute("SELECT * FROM studio_runs WHERE id=?", (key,)).fetchone()
    if old:
        if old["fingerprint"] != fingerprint:
            raise ValueError("Execution ID has different inputs. Create a new run.")
        log(db, actor, "retried", key)
        return unpack(old)
    if db.execute("SELECT count(*) FROM studio_runs").fetchone()[0] >= 2000:
        raise OverflowError("Execution capacity reached. Back up and rotate this installation.")
    case = data["case"]
    validate(case)
    stream = None
    result = dict(id=key, created=now(), mode=mode, project=case["project"], case=case,
                  actor=actor, engine="refund-assurance-2", input_hash=fingerprint)
    if mode == "simulate":
        if set(data) != {"run_id", "case", "adapter"}:
            raise ValueError("Only the named test adapters are available.")
        result.update(agent="reference-v2", adapter=data["adapter"])
        result.update(execute(case, adapter=data["adapter"]))
    elif mode == "capture":
        capture = data["capture"]
        if isinstance(capture, str):
            capture = strict_json(capture)
        if not isinstance(capture, dict) or capture.get("status") != "finished":
            raise ValueError("Use a finished CLI capture.")
        if digest({k: v for k, v in capture.items() if k != "checksum"}) != capture.get("checksum"):
            raise ValueError("Capture checksum mismatch.")
        if capture["case"] != case or capture["id"] != key or capture["adapter"] not in ("stable", "fresh"):
            raise ValueError("Mismatched capture identity.")
        if not isinstance(capture["agent"], str) or not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,100}", capture["agent"]):
            raise ValueError("Supply a short, non-sensitive agent version.")
        if not isinstance(capture["trials"], list) or not 1 <= len(capture["trials"]) <= case["repeat"]:
            raise ValueError("Invalid trial count.")
        trials = []
        for item in capture["trials"]:
            if not isinstance(item, dict) or not isinstance(item.get("report"), dict):
                raise ValueError("Invalid captured trial.")
            elapsed = item["report"]["elapsed_ms"]
            if type(elapsed) not in (int, float) or not 0 <= elapsed <= 10**9:
                raise ValueError("Invalid duration.")
            report = assess(case, item["events"], item["complete"], elapsed)
            timeline, usage = capture_trace(item, case, capture["adapter"])
            trials.append(dict(events=item["events"], complete=item["complete"], report=report,
                               timeline=timeline, usage=usage))
        if len(trials) < case["repeat"] and trials[-1]["complete"]:
            raise ValueError("Missing completed trials.")
        result.update(agent=capture["agent"], adapter=capture["adapter"], capture_hash=capture["checksum"],
                      trials=trials, summary=summary(case, trials))
    elif mode == "reevaluate":
        prior = read_run(db, data["source"])
        if any(case[k] != prior["case"][k] for k in case if k not in RULES or k in (
                "order", "transaction", "currency", "paid", "previous", "destination", "age_days")):
            raise ValueError("Keep the original transaction and execution conditions. Edit policy only.")
        trials = []
        for trial in prior["trials"]:
            report = assess(case, trial["events"], trial["complete"], trial["report"]["elapsed_ms"])
            trials.append(dict(trial, report=report))
        result.update(source=prior["id"], agent=prior["agent"], trials=trials, summary=summary(case, trials))
    else:
        if set(data) != {"case", "run_id", "agent", "events", "complete"}:
            raise ValueError("Import case, agent, run_id, complete and events only.")
        agent = identifier(data["agent"], "Agent version")
        events = validate_events(data["events"])
        if mode == "monitor":
            stream = digest([case["project"], case["transaction"]])
            last = db.execute("SELECT * FROM studio_runs WHERE stream=? ORDER BY rowid DESC LIMIT 1", (stream,)).fetchone()
            if last:
                prior = unpack(last)
                if policy(prior["case"])["version"] != policy(case)["version"]:
                    raise ValueError("This transaction already has a frozen policy. Reevaluate separately.")
                result["source"] = prior["id"]
                events = prior["trials"][0]["events"] + events
            # Repeated snapshot rows cannot consume the stream limit or count twice.
            events = list({digest(event): event for event in events}.values())
        report = assess(case, events, data["complete"])
        trials = [dict(events=events, complete=data["complete"], report=report, timeline=[], usage=None)]
        result.update(agent=agent, trials=trials, summary=summary(case, trials))
    checksum = digest(result)
    db.execute("INSERT INTO studio_runs VALUES(?,?,?,?,?,?,?,?)",
               (key, result["created"], mode, case["project"], stream, fingerprint, json.dumps(result), checksum))
    log(db, actor, mode, key, checksum=checksum, policy=result["summary"]["policy"],
        verdict=result["summary"]["verdict"], source=result.get("source"))
    return result


def api(env, send, connection):
    who = identity(env)
    if not who:
        return send("403 Forbidden", {"error": "Connect with a valid workspace token."})
    actor, role = who
    route, method = env["PATH_INFO"].removeprefix("/api/studio/"), env["REQUEST_METHOD"]
    if method == "POST":
        if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
            return send("415 Unsupported Media Type", {"error": "Use application/json."})
        size = int(env.get("CONTENT_LENGTH") or "0")
        if not 0 < size <= 524288:
            return send("413 Payload Too Large", {"error": "Use JSON up to 512 KiB."})
        data = strict_json(env["wsgi.input"].read(size))
        if not isinstance(data, dict):
            raise ValueError("Send a JSON object.")
        if role != "owner" and not (role == "reviewer" and route in ("simulate", "import", "reevaluate", "capture", "parse")):
            return send("403 Forbidden", {"error": "Your role cannot perform that action."})
        if route == "parse":
            if not isinstance(data.get("text"), str):
                raise ValueError("Choose a JSON file.")
            parsed = strict_json(data["text"])
            if not isinstance(parsed, dict):
                raise ValueError("Expected a JSON object.")
            if "case" in parsed:
                validate(parsed["case"])
            else:
                case = parsed.copy()
                if case.pop("adapter", "stable") not in ("stable", "fresh"):
                    raise ValueError("Unknown retry adapter.")
                validate(case)
            return send("200 OK", parsed)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if method == "GET" and route == "index":
            cases = [dict(id=r["id"], version=r["version"], case=json.loads(r["body"])) for r in db.execute(
                """SELECT * FROM studio_cases WHERE (id,version) IN
                (SELECT id,max(version) FROM studio_cases GROUP BY id) AND archived=0 ORDER BY rowid DESC""")]
            runs = [dict(r) for r in db.execute("""SELECT id,created,project,mode,
                json_extract(body,'$.summary.verdict') AS verdict, json_extract(body,'$.agent') AS agent
                FROM studio_runs ORDER BY rowid DESC LIMIT 100""")]
            log(db, actor, "listed", "workspace")
            return send("200 OK", dict(cases=cases, runs=runs, actor=actor, role=role, incidents=incidents(db)))
        if method == "GET" and route == "audit":
            log(db, actor, "audited", "workspace")
            head = verify_log(db)
            return send("200 OK", dict(head=head, entries=[dict(r) for r in db.execute(
                "SELECT * FROM studio_log ORDER BY seq DESC LIMIT 100")]))
        if method == "GET" and route.startswith(("run/", "export/")):
            result = read_run(db, route.split("/", 1)[1])
            log(db, actor, "exported" if route.startswith("export/") else "opened", result["id"])
            return send("200 OK", dict(result, checksum=digest(result)))
        if method == "POST":
            try:
                if route in ("save", "archive"):
                    return send("200 OK", save_case(db, actor, data, route == "archive"))
                if route in ("simulate", "monitor", "import", "reevaluate", "capture"):
                    result = create_run(db, actor, route, data)
                    return send("200 OK", dict(result, checksum=digest(result)))
                if route in ("approve", "reject"):
                    result = read_run(db, data["id"])
                    if route == "approve" and (result["summary"]["verdict"] != "PASS" or
                                              result["mode"] in ("monitor", "reevaluate")):
                        raise ValueError("Approval requires a passing execution under the original policy.")
                    log(db, actor, route, result["id"], checksum=digest(result))
                    return send("200 OK", dict(recorded=route, actor=actor))
            except KeyError:
                raise ValueError("Missing a required request field.") from None
    return send("404 Not Found", {"error": "Unknown studio route."})
