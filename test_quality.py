"""Regressions found during the December 9 adversarial review."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import app
import engine

ROOT = Path(__file__).parent


class PackagingTests(unittest.TestCase):
    def test_standalone_generation_has_no_external_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            for name in ("make_offline.py", "engine.py"):
                shutil.copy2(ROOT / name, target / name)
            shutil.copytree(ROOT / "web", target / "web")
            subprocess.run([sys.executable, "make_offline.py"], cwd=target, check=True)
            html = (target / "START-HERE.html").read_text(encoding="utf8")
            self.assertFalse(re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"#]+)"', html))
            self.assertEqual(html.count("const OrderAudit ="), 1)
            self.assertNotIn('href="./"', html)
            self.assertIn("function simulate(", html)


class PartialEvidenceTests(unittest.TestCase):
    def test_settled_violations_survive_provider_failure(self):
        def interrupted(store, usage):
            store.call("lookup", {})
            store.call("refund", {})
            store.call("refund", {})
            raise RuntimeError("Injected failure after settlement")

        for scenario, version in (("delayed", "retry"), ("policy", "policy")):
            with self.subTest(scenario=scenario), patch("engine.model_agent", interrupted):
                report = engine.run_side(engine.validate({"mode": "model", "scenario": scenario}), version)
                self.assertEqual(report["verdict"], "BLOCK")
                self.assertTrue(report["error"])
                self.assertTrue(any(not check["pass"] for check in report["checks"]))

    def test_incomplete_allowed_settlement_holds(self):
        def interrupted(store, usage):
            store.call("refund", {})
            raise RuntimeError("Injected missing final outcome")

        with patch("engine.model_agent", interrupted):
            report = engine.run_side(engine.validate({"mode": "model"}), "fixed")
        self.assertEqual(report["verdict"], "HOLD")
        self.assertEqual(report["total"], 79900)


class HealthTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        database = patch.object(app, "DB", Path(temporary.name) / "health.db")
        database.start()
        self.addCleanup(database.stop)
        app.initialize()

    def health(self):
        statuses = []
        body = app.application({"PATH_INFO": "/health", "REQUEST_METHOD": "GET"},
                               lambda status, headers: statuses.append(status))
        return statuses[0], json.loads(b"".join(body))

    def test_health_requires_worker_progress(self):
        with patch.object(app, "WORKER_HEARTBEAT", 0):
            self.assertEqual(self.health()[0], "503 Service Unavailable")
        with patch.object(app, "WORKER_HEARTBEAT", time.monotonic()):
            status, body = self.health()
            self.assertEqual(status, "200 OK")
            self.assertEqual(body["status"], "ready")
        with patch.object(app, "WORKER_HEARTBEAT", time.monotonic() - 241):
            self.assertEqual(self.health()[0], "503 Service Unavailable")

    def test_health_detects_missing_queue_schema(self):
        with app.connection() as database:
            database.execute("DROP TABLE runs")
        with patch.object(app, "WORKER_HEARTBEAT", time.monotonic()):
            self.assertEqual(self.health()[0], "503 Service Unavailable")

    def test_worker_exception_holds_immediately_and_next_job_completes(self):
        first = app.enqueue(engine.validate({}), "failed", "test")
        second = app.enqueue(engine.validate({"version": "fixed"}), "next", "test")
        with patch("engine.compare", side_effect=RuntimeError("private failure detail")):
            self.assertTrue(app.work_one())
        self.assertTrue(app.work_one())
        with app.connection() as database:
            failed = database.execute("SELECT state,ended FROM runs WHERE id=?", (first,)).fetchone()
            self.assertEqual(failed["state"], "interrupted")
            self.assertIsNotNone(failed["ended"])
            self.assertEqual(database.execute("SELECT state FROM runs WHERE id=?", (second,)).fetchone()[0], "done")
            events = [row[0] for row in database.execute("SELECT event FROM audit WHERE id=?", (first,))]
            self.assertTrue(any("release held" in event for event in events))
            self.assertFalse(any("private failure detail" in event for event in events))


if __name__ == "__main__":
    unittest.main()
