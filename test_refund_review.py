import concurrent.futures
import io
import json
import os
import runpy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import app
import refund_review as review
from replaydesk_client import ReplayDesk, RefuseRedirects
from urllib.error import HTTPError


class ClientTests(unittest.TestCase):
    def test_compact_export_stays_within_upload_limit(self):
        data = evidence()
        data["events"] = [dict(data["events"][0], event_id=str(index).zfill(20),
                               operation_id="o" * 55, receipt_id="r" * 15)
                          for index in range(5000)]
        compact = json.dumps(data, separators=(",", ":")).encode()
        self.assertLess(len(compact), 1048576)
        self.assertGreater(len(json.dumps(data).encode()), 1048576)
        review.normalize(data)
        with patch("replaydesk_client.build_opener") as factory:
            factory.return_value.open.return_value.__enter__.return_value = io.StringIO('{}')
            ReplayDesk("https://example.test").submit(data)
            request = factory.return_value.open.call_args.args[0]
            self.assertEqual(request.data, compact)

    def test_remote_credentials_require_https_and_redirects_are_refused(self):
        for url in ("http://remote.example", "https:///missing", "https://user:password@host", "https://host/?token=x"):
            with self.assertRaises(ValueError):
                ReplayDesk(url)
        self.assertEqual(ReplayDesk("https://example.test/prefix/").base_url, "https://example.test/prefix")
        with self.assertRaises(HTTPError) as caught:
            RefuseRedirects().redirect_request(type("Request", (), {"full_url": "https://example.test"})(),
                                              None, 302, "redirect", {}, "http://elsewhere.test")
        caught.exception.close()


def evidence():
    return dict(schema="replaydesk.refunds.v1", project="store", run_id="trial", currency="INR", complete=True,
                orders=[dict(order_id="order", limit_minor=1000, eligible=True)],
                events=[dict(event_id="e1", order_id="order", operation_id="op1", receipt_id="r1", amount_minor=600, status="succeeded"),
                        dict(event_id="e2", order_id="order", operation_id="op2", receipt_id="r2", amount_minor=400, status="succeeded")])


class LedgerTests(unittest.TestCase):
    def test_partial_refunds_are_valid(self):
        result = review.analyze(review.normalize(evidence()))
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["settled_minor"], 1000)

    def test_duplicate_operation_and_sandbox(self):
        data = evidence()
        data["events"][1].update(operation_id="op1", amount_minor=600)
        result = review.analyze(data)
        self.assertEqual(result["verdict"], "BLOCK")
        self.assertEqual(result["excess_minor"], 200)
        self.assertEqual({f["rule"] for f in result["findings"]}, {"duplicate-operation", "refund-limit"})
        fixed = review.replay(data)
        self.assertEqual(fixed["result"]["verdict"], "PASS")
        self.assertEqual(fixed["result"]["settled_minor"], 600)
        self.assertEqual(data["events"][1]["status"], "succeeded")

    def test_repeated_receipt_observation_is_not_another_payment(self):
        data = evidence()
        data["events"].append(dict(data["events"][0], event_id="e3"))
        self.assertEqual(review.analyze(data)["settled_minor"], 1000)
        self.assertEqual(review.analyze(data)["verdict"], "PASS")

    def test_duplicate_observation_of_suppressed_receipt_stays_suppressed(self):
        data = evidence()
        data["events"][1].update(operation_id="op1", amount_minor=600)
        data["events"].append(dict(data["events"][1], event_id="e3"))
        self.assertEqual(review.replay(data)["result"]["settled_minor"], 600)

    def test_unknown_and_conflicting_evidence_never_gets_sandbox_pass(self):
        for change in ("unknown", "incomplete", "conflict"):
            data = evidence()
            if change == "unknown":
                data["events"][1].update(status="unknown", receipt_id=None)
            elif change == "incomplete":
                data["complete"] = False
            else:
                data["events"][1]["receipt_id"] = "r1"
            self.assertEqual(review.analyze(data)["verdict"], "HOLD")
            self.assertEqual(review.replay(data)["result"]["verdict"], "HOLD")

    def test_ineligible_settlement_blocks_and_replay_guards_it(self):
        data = evidence()
        data["orders"][0]["eligible"] = False
        self.assertEqual(review.analyze(data)["excess_minor"], 1000)
        self.assertEqual(review.replay(data)["result"]["settled_minor"], 0)

    def test_validation_and_sensitive_field_allowlist(self):
        data = evidence()
        data["customer_email"] = "private@example.com"
        data["events"][0]["authorization"] = "secret"
        clean = review.normalize(data)
        self.assertNotIn("private", json.dumps(clean))
        self.assertNotIn("secret", json.dumps(clean))
        for invalid in (True, -1, 1.5, "600"):
            data = evidence()
            data["events"][0]["amount_minor"] = invalid
            with self.assertRaises(ValueError):
                review.normalize(data)


class ReviewAPITests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        setting = patch.object(app, "DB", Path(temporary.name) / "reviews.db")
        setting.start(); self.addCleanup(setting.stop)
        auth = patch.dict(os.environ, {"REPLAY_WORKSPACE_TOKEN": "test-secret", "HOST": "0.0.0.0"})
        auth.start(); self.addCleanup(auth.stop)
        app.initialize()

    def call(self, path="/api/reviews", method="GET", payload=None, token="test-secret"):
        raw = json.dumps(payload).encode() if payload is not None else b""
        status = []
        env = dict(PATH_INFO=path, REQUEST_METHOD=method, CONTENT_TYPE="application/json", CONTENT_LENGTH=str(len(raw)),
                   HTTP_AUTHORIZATION="Bearer " + token, REMOTE_ADDR="127.0.0.1", HTTP_HOST="127.0.0.1")
        env["wsgi.input"] = io.BytesIO(raw)
        body = b"".join(app.application(env, lambda code, headers: status.append(code)))
        return status[0], json.loads(body)

    def test_auth_applies_to_all_review_routes(self):
        for path, method in (("/api/reviews", "GET"), ("/api/reviews", "POST"), ("/api/reviews/" + "a"*64, "GET"), ("/api/reviews/" + "a"*64 + "/replay", "POST")):
            self.assertEqual(self.call(path, method, evidence(), token="wrong")[0], "403 Forbidden")
        with patch.dict(os.environ, {"REPLAY_WORKSPACE_TOKEN": ""}):
            self.assertEqual(self.call()[0], "403 Forbidden")

    def test_local_access_rejects_remote_hosts_and_addresses(self):
        with patch.dict(os.environ, {"REPLAY_WORKSPACE_TOKEN": "", "HOST": "127.0.0.1"}):
            local = {"REMOTE_ADDR": "127.0.0.1", "HTTP_HOST": "localhost:8765"}
            self.assertTrue(review.authorized(local))
            self.assertFalse(review.authorized(dict(local, HTTP_HOST="untrusted.example:8765")))
            self.assertFalse(review.authorized(dict(local, REMOTE_ADDR="192.0.2.1")))
            self.assertFalse(review.authorized(dict(local, HTTP_HOST="")))

    def test_storage_capacity_and_retry_at_capacity(self):
        status, saved = self.call(method="POST", payload=evidence())
        self.assertEqual(status, "200 OK")
        with app.connection() as db:
            db.executemany("INSERT INTO reviews VALUES(?,?,?,?,?,?)",
                           [(str(i), "capacity", str(i), 0, "{}", "{}") for i in range(999)])
        self.assertEqual(self.call(method="POST", payload=evidence())[1]["id"], saved["id"])
        another = evidence()
        another["run_id"] = "another"
        self.assertEqual(self.call(method="POST", payload=another)[0], "429 Too Many Requests")

    def test_ingestion_concurrency_conflict_persistence_and_replay(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            responses = list(pool.map(lambda _: self.call(method="POST", payload=evidence()), range(12)))
        self.assertTrue(all(status == "200 OK" for status, _ in responses))
        ids = {body["id"] for _, body in responses}
        self.assertEqual(len(ids), 1)
        key = ids.pop()
        changed = evidence(); changed["events"][0]["amount_minor"] = 700
        self.assertEqual(self.call(method="POST", payload=changed)[0], "409 Conflict")
        app.initialize()
        self.assertEqual(len(self.call()[1]["reviews"]), 1)
        self.assertEqual(self.call("/api/reviews/" + key)[1]["report"]["verdict"], "PASS")
        self.assertEqual(self.call("/api/reviews/" + key + "/replay", "POST", {})[1]["result"]["verdict"], "PASS")

    def test_backup_restores_reviews_and_protects_existing_files(self):
        self.call(method="POST", payload=evidence())
        backup = runpy.run_path(str(Path(__file__).parent / "backup-workspace.py"))["backup"]
        destination = app.DB.with_name("snapshot.db")
        self.assertEqual(backup(app.DB, destination), {"runs": 0, "reviews": 1})
        with self.assertRaises(FileExistsError):
            backup(app.DB, destination)
        with patch.object(app, "DB", destination):
            self.assertEqual(self.call()[1]["reviews"][0]["run_id"], "trial")


if __name__ == "__main__":
    unittest.main()
