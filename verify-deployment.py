"""Run two fixture jobs through the installed service. Save a receipt for the review."""
import argparse
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

def verify(base):
    base = base.rstrip("/")
    def request(path, payload=None, key=None):
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        if key:
            headers["Idempotency-Key"] = key
        body = json.dumps(payload).encode() if payload is not None else None
        with urlopen(Request(base + path, data=body, headers=headers), timeout=10) as response:
            return json.load(response)

    health = request("/health")
    version = request("/version")
    if not version.get("build") or health.get("build") != version["build"]:
        raise RuntimeError("The health and version endpoints did not identify the same build.")
    runs = []
    for candidate, expected in [("retry", "BLOCK"), ("fixed", "PASS")]:
        payload = {"version": candidate, "mode": "fixture", "scenario": "delayed", "amount": 79900}
        key = uuid.uuid4().hex
        start = time.monotonic()
        rid = request("/runs", payload, key)["id"]
        if request("/runs", payload, key)["id"] != rid:
            raise RuntimeError("The API queued a repeated request twice.")
        for _ in range(60):
            report = request("/runs/" + rid)
            if report["state"] == "done":
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Run did not finish within the polling period.")
        result = report["report"]
        if result["verdict"] != expected:
            raise RuntimeError("Unexpected release decision for " + candidate)
        expected_total = 159800 if candidate == "retry" else 79900
        if result["candidate"]["total"] != expected_total:
            raise RuntimeError("Unexpected settled amount for " + candidate)
        if result["baseline"]["verdict"] != "PASS" or result["baseline"]["total"] != 79900:
            raise RuntimeError("Reference control failed for " + candidate)
        if request("/runs/" + rid + "/report") != report:
            raise RuntimeError("Downloaded report differs from the saved run.")
        runs.append({"candidate": candidate, "run_id": rid, "verdict": result["verdict"],
                     "settled_paise": result["candidate"]["total"], "attempt": report["attempt"],
                     "elapsed_seconds": round(time.monotonic()-start,3)})
    return {"recorded_at": datetime.now(timezone.utc).isoformat(), "service": base, "build": version["build"],
            "runs": runs, "metrics_after": request("/api/metrics")}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Running ReplayDesk service, for example http://127.0.0.1:8765")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(verify(args.url), indent=2)
    if args.output:
        args.output.write_text(result+"\n", encoding="utf8")
    print(result)
