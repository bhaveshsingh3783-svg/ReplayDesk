"""Run two fixture jobs through the installed service. Save a receipt for the review."""
import argparse
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from replaydesk_client import ReplayDesk, RefuseRedirects

def verify(base, workspace=False):
    base = base.rstrip("/")
    token = os.getenv("REPLAY_WORKSPACE_TOKEN", "") if workspace else ""
    client = ReplayDesk(base, token) if workspace else None
    def request(path, payload=None, key=None):
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        if token and path.startswith(("/api/reviews", "/api/studio/")):
            headers["Authorization"] = "Bearer " + token
        if key:
            headers["Idempotency-Key"] = key
        body = json.dumps(payload).encode() if payload is not None else None
        with build_opener(RefuseRedirects()).open(Request(base + path, data=body, headers=headers), timeout=10) as response:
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
    receipt = {"recorded_at": datetime.now(timezone.utc).isoformat(), "service": base, "build": version["build"],
               "runs": runs, "metrics_after": request("/api/metrics")}
    if workspace:
        with build_opener(RefuseRedirects()).open(base + "/studio", timeout=10) as response:
            if b"Run reference test" not in response.read():
                raise RuntimeError("Refund Studio is unavailable.")
        case = json.loads((Path(__file__).parent / "examples" / "partial.json").read_text())
        receipt["studio"] = []
        for adapter, expected, total in (("fresh", "BLOCK", 400000), ("stable", "PASS", 200000)):
            payload = dict(run_id=uuid.uuid4().hex, case=case, adapter=adapter)
            run = request("/api/studio/simulate", payload)
            if run["summary"]["verdict"] != expected or run["trials"][0]["report"]["settled"] != total:
                raise RuntimeError("Refund Studio returned the wrong decision or amount.")
            if request("/api/studio/export/" + run["id"]) != run:
                raise RuntimeError("Stored Studio evidence differs from the execution.")
            receipt["studio"].append(dict(id=run["id"], checksum=run["checksum"], verdict=expected))
        if token:
            try:
                with build_opener(RefuseRedirects()).open(base + "/api/reviews", timeout=10):
                    raise RuntimeError("The workspace accepted a request without its token.")
            except HTTPError as error:
                with error:
                    if error.code != 403:
                        raise
        data = json.loads((Path(__file__).parent / "examples" / "refund-run.json").read_text(encoding="utf8"))
        data["run_id"] = "deployment-" + uuid.uuid4().hex
        reviewed = client.submit(data)
        if reviewed["report"]["verdict"] != "BLOCK" or reviewed["report"]["settled_minor"] != 1200:
            raise RuntimeError("The deployed workspace did not detect the duplicate refund.")
        if client.submit(data)["id"] != reviewed["id"]:
            raise RuntimeError("The workspace duplicated an identical import.")
        saved = request("/api/reviews/" + reviewed["id"])
        if saved != reviewed:
            raise RuntimeError("The saved review differs from the import response.")
        sandbox = request("/api/reviews/" + reviewed["id"] + "/replay", {})
        if sandbox["result"]["verdict"] != "PASS" or sandbox["result"]["settled_minor"] != 600:
            raise RuntimeError("The deployed safeguard comparison failed.")
        receipt["workspace"] = {"review": reviewed, "sandbox": sandbox,
                                "token_required": bool(token), "identical_retry_reused_review": True}
    return receipt

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Running ReplayDesk service, for example http://127.0.0.1:8765")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workspace", action="store_true", help="Also verify private refund reviews using REPLAY_WORKSPACE_TOKEN when configured")
    args = parser.parse_args()
    result = json.dumps(verify(args.url, workspace=args.workspace), indent=2)
    if args.output:
        args.output.write_text(result+"\n", encoding="utf8")
    print(result)
