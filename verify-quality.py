"""Exercise the real local service with an isolated database and save observed evidence."""
import concurrent.futures
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import runpy
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from replaydesk_client import ReplayDesk
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent


def main():
    with tempfile.TemporaryDirectory() as temporary:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        environment = dict(os.environ, HOST="127.0.0.1", PORT=str(port),
                           REPLAY_DB=str(Path(temporary) / "runs.db"),
                           OPENAI_API_KEY="", REPLAY_OPERATOR_TOKEN="", REPLAY_WORKSPACE_TOKEN="", REPLAY_USERS="",
                           BUILD_SHA="quality-review-local")
        process = None

        def call(path, data=None, headers=None):
            request = Request(base + path, data=data, headers=headers or {})
            try:
                response = urlopen(request, timeout=10)
            except HTTPError as error:
                response = error
            with response:
                # Waitress can close after rejecting a body at its size limit.
                # The HTTP status is sufficient for this rejection check.
                body = b"" if response.status == 413 else response.read()
                return response.status, dict(response.headers), body

        def start():
            child = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=environment,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                try:
                    if call("/health")[0] == 200:
                        return child
                except (URLError, ConnectionError):
                    pass
                if child.poll() is not None:
                    raise RuntimeError("Service exited during startup")
                time.sleep(0.1)
            child.terminate()
            child.wait(timeout=5)
            raise RuntimeError("Service did not become healthy")

        try:
            process = start()
            receipt = runpy.run_path(str(ROOT / "verify-deployment.py"))["verify"](base)
            assert call("/studio")[0] == 200
            assert call("/api/studio/index", headers={"Host": "untrusted.example"})[0] == 403
            captures = json.loads((ROOT / "evidence/model-regression.json").read_text())
            studio = []
            for capture, expected in zip(captures, ["BLOCK", "BLOCK", "PASS", "PASS"], strict=True):
                payload = dict(case=capture["case"], run_id=capture["id"], capture=capture)
                status, _, raw = call("/api/studio/capture", json.dumps(payload).encode(), {"Content-Type": "application/json"})
                saved = json.loads(raw)
                assert status == 200 and saved["summary"]["verdict"] == expected, saved
                assert saved["summary"] == capture["summary"]
                for actual, original in zip(saved["trials"], capture["trials"], strict=True):
                    for key in ("timeline", "events", "usage", "complete"):
                        assert actual[key] == original[key]
                    for key in ("verdict", "settled", "credited", "outstanding", "unauthorized"):
                        assert actual["report"][key] == original["report"][key]
                studio.append(dict(id=saved["id"], checksum=saved["checksum"], verdict=expected))
            receipt["studio"] = studio
            receipts = []
            for index in range(40):
                adapter = "fresh" if index % 2 else "stable"
                payload = dict(case=dict(captures[1]["case"], repeat=1, min_trials=1),
                               run_id="local-" + str(index), adapter=adapter)
                started = time.perf_counter()
                status, _, raw = call("/api/studio/simulate", json.dumps(payload).encode(), {"Content-Type": "application/json"})
                receipts.append(round((time.perf_counter()-started)*1000, 3))
                assert status == 200 and json.loads(raw)["summary"]["verdict"] == ("BLOCK" if index % 2 else "PASS")
            receipt["studio_local_ms"] = dict(samples=receipts, median=statistics.median(receipts),
                                              p95=sorted(receipts)[37], scope="40 sequential reference trials over HTTP")
            imported = json.loads((ROOT / "examples" / "refund-run.json").read_text())
            client = ReplayDesk(base)
            reviewed = client.submit(imported)
            assert reviewed["report"]["verdict"] == "BLOCK"
            assert client.submit(imported)["id"] == reviewed["id"]
            status, _, body = call("/api/reviews/" + reviewed["id"] + "/replay", b"{}", {"Content-Type": "application/json"})
            sandbox = json.loads(body)
            assert status == 200 and sandbox["result"]["verdict"] == "PASS"
            assert sandbox["result"]["settled_minor"] == 600
            receipt["imported_ledger"] = {"review": reviewed, "sandbox": sandbox}
            # Exercise the maximum record count with many independent findings.
            large = dict(imported, project="capacity-check", run_id="capacity-0",
                         orders=[dict(order_id="order", eligible=False, limit_minor=0)],
                         events=[dict(event_id="e" + str(i), order_id="order", operation_id="op",
                                      receipt_id="r" + str(i), amount_minor=1, status="succeeded")
                                 for i in range(5000)])
            samples = []
            for attempt in range(5):
                large["run_id"] = "capacity-" + str(attempt)
                started = time.perf_counter()
                capacity = client.submit(large)
                samples.append(round((time.perf_counter() - started) * 1000, 3))
                assert capacity["report"]["verdict"] == "BLOCK"
                assert capacity["report"]["settled_minor"] == 5000
                assert len(capacity["report"]["findings"]) == 14999
            receipt["capacity"] = {"events_per_export": 5000, "findings_per_report": 14999,
                                   "request_bytes": len(json.dumps(large, separators=(",", ":")).encode()),
                                   "http_latency_ms": samples, "median_ms": statistics.median(samples),
                                   "scope": "Five sequential local imports at maximum event count. Synthetic worst-case findings. No production throughput claim."}
            security = []
            cases = [
                ("wrong content type", "/runs", b"{}", {}, 415),
                ("malformed JSON", "/runs", b"{", {"Content-Type": "application/json"}, 400),
                ("oversized payload", "/runs", b"x" * 4097, {"Content-Type": "application/json"}, 413),
                ("live mode requires credentials", "/runs", b'{"mode":"model"}', {"Content-Type": "application/json"}, 403),
                ("invalid request key", "/runs", b"{}", {"Content-Type": "application/json", "Idempotency-Key": "bad key"}, 400),
                ("missing resource", "/missing", None, {}, 404),
            ]
            for label, path, body, headers, expected in cases:
                status, _, _ = call(path, body, headers)
                assert status == expected, (label, status)
                security.append({"check": label, "status": status})
            status, headers, _ = call("/")
            assert status == 200
            assert headers["X-Content-Type-Options"] == "nosniff"
            assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
            assets = {}
            for name in ("app.js", "style.css", "order-audit.js", "published-cases.js", "case-desk.js",
                         "workspace.js", "workspace.css", "studio.js", "studio.css"):
                status, headers, body = call("/" + name)
                assert status == 200 and "text/html" not in headers["Content-Type"]
                assert body == (ROOT / "web" / name).read_bytes()
                assets[name] = hashlib.sha256(body).hexdigest()
            assert call("/workspace")[0] == 200
            assert call("/api/reviews", headers={"Host": "untrusted.example"})[0] == 403
            timings = []

            def submit(_):
                before = time.perf_counter()
                status, _, body = call("/runs", b'{"version":"fixed"}',
                                       {"Content-Type": "application/json", "Idempotency-Key": "concurrent-retry"})
                assert status == 202
                return json.loads(body)["id"], (time.perf_counter() - before) * 1000

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                submissions = list(pool.map(submit, range(16)))
            assert len({row[0] for row in submissions}) == 1
            timings = [row[1] for row in submissions]
            assert call("/runs", b'{"amount":1}', {"Content-Type": "application/json", "Idempotency-Key": "concurrent-retry"})[0] == 400
            process.terminate()
            process.wait(timeout=5)
            process = start()
            status, _, body = call("/api/reviews/" + reviewed["id"])
            assert status == 200 and json.loads(body) == reviewed
            receipt["imported_ledger"]["survived_restart"] = True
            for capture in studio:
                status, _, body = call("/api/studio/export/" + capture["id"])
                assert status == 200 and json.loads(body)["checksum"] == capture["checksum"]
                capture["survived_restart"] = True
            for run in receipt["runs"]:
                status, _, body = call("/runs/" + run["run_id"])
                saved = json.loads(body)
                assert status == 200 and saved["state"] == "done"
                assert saved["report"]["candidate"]["total"] == run["settled_paise"]
                assert saved["report"]["verdict"] == run["verdict"]
                run["reopened_after_process_restart"] = True
            receipt.update(security=security, asset_sha256=assets,
                           concurrent_retries={"requests": 16, "unique_jobs": 1,
                                               "median_ms": round(statistics.median(timings), 3),
                                               "max_ms": round(max(timings), 3)},
                           scope="Local HTTP process with temporary SQLite database. Fixture mode. No model calls.")
            try:
                receipt["server"] = "waitress " + importlib.metadata.version("waitress")
            except importlib.metadata.PackageNotFoundError:
                receipt["server"] = "stdlib development server"
            receipt["python"] = sys.version.split()[0]
            target = ROOT / "evidence" / "QUALITY-HTTP.json"
            target.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
            print(json.dumps(receipt, indent=2))
        finally:
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    main()
