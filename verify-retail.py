"""Import every normalized cancellation order via a fresh private HTTP installation."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import secrets
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request
from assurance import digest, strict_json
from replaydesk_client import RefuseRedirects

ROOT = Path(__file__).resolve().parent


def verify(folder):
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ValueError("No order projections found.")
    token = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory() as temporary:
        db = Path(temporary) / "orders.sqlite"
        backup = Path(temporary) / "copy.sqlite"
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, HOST="127.0.0.1", PORT=str(port), REPLAY_DB=str(db),
                   REPLAY_WORKSPACE_TOKEN=token, OPENAI_API_KEY="", REPLAY_USERS="", REPLAY_OPERATOR_TOKEN="")

        def call(path, payload=None):
            headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
            request = Request(base + path, data=payload, headers=headers)
            with build_opener(ProxyHandler({}), RefuseRedirects()).open(request, timeout=15) as response:
                return strict_json(response.read())

        def check(path):
            raw = path.read_bytes()
            source = strict_json(raw)
            start = time.perf_counter()
            result = call("/api/studio/import", raw)
            elapsed = round((time.perf_counter()-start)*1000,3)
            if result["case"] != source["case"] or result["trials"][0]["events"] != source["events"]:
                raise RuntimeError("Altered evidence in " + path.name)
            if result != call("/api/studio/import", raw):
                raise RuntimeError("Duplicate submission changed the result.")
            checksum = result.pop("checksum")
            if digest(result) != checksum:
                raise RuntimeError("Execution checksum mismatch.")
            return dict(id=result["id"], source_sha256=sha256(raw).hexdigest(), checksum=checksum,
                        verdict=result["summary"]["verdict"], elapsed_ms=elapsed)

        def restored(row):
            record = call("/api/studio/export/" + row["id"])
            if record.pop("checksum") != row["checksum"] or digest(record) != row["checksum"]:
                raise RuntimeError("Restored evidence differs.")

        for phase in ("ingest", "restore"):
            process = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    try:
                        if call("/health")["status"] == "ready":
                            break
                    except (ConnectionError, URLError):
                        time.sleep(0.1)
                else:
                    raise RuntimeError("Health check failed.")
                with ThreadPoolExecutor(4) as pool:
                    if phase == "ingest":
                        rows = list(pool.map(check, files))
                        runpy.run_path(str(ROOT/"backup-workspace.py"))["backup"](db, backup)
                        env["REPLAY_DB"] = str(backup)
                    else:
                        list(pool.map(restored, rows))
                        head = call("/api/studio/audit")["head"]
            finally:
                process.terminate()
                process.wait(timeout=10)
        latency = sorted(r["elapsed_ms"] for r in rows)
        return dict(at=datetime.now(timezone.utc).isoformat(), imported=len(rows),
                    unique=len({r["id"] for r in rows}), repeated_and_restored=len(rows), audit_head=head,
                    verdicts=Counter(r["verdict"] for r in rows),
                    local_ms=dict(median=statistics.median(latency), maximum=max(latency)),
                    scope="Order-level HTTP imports with 4 clients. Task-level reasons are evaluated separately.",
                    runs=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = verify(args.folder)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print({k: v for k, v in report.items() if k != "runs"})
