"""Acceptance cases use explicit business outcomes, plus randomized amount invariants."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import random
import runpy
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import app
from assurance import assess, minor, strict_json, validate
import refund_review
from run_case import run_file
from sandbox import execute, reference
import studio
from test_refund_review import evidence

ROOT = Path(__file__).parent


def case(**changes):
    return dict(json.loads((ROOT / "examples/partial.json").read_text()), **changes)


def event(receipt="p1", value=200000, **changes):
    return dict(dict(receipt=receipt, operation="return-1", order="ord-389", transaction="charge-389",
                     destination="original-card", minor=value, currency="INR", status="succeeded"), **changes)


class Acceptance(unittest.TestCase):
    def test_financial_contract(self):
        for c, events, expected in [
            (case(), [event()], ("PASS", 0, 0)),
            (case(), [], ("BLOCK", 0, 200000)),
            (case(), [event(value=40000)], ("BLOCK", 0, 160000)),
            (case(), [event(), event("p2")], ("BLOCK", 200000, 0)),
            (case(authorized="6000"), [event(),event("p2")], ("BLOCK", 200000, 0)),
            (case(), [event("p1",110100),event("p2",89900,operation="other")], ("PASS", 0, 0)),
            (case(), [event(destination="card2")], ("BLOCK", 200000, 200000)),
            (case(), [event(order="other")], ("BLOCK", 200000, 200000)),
            (case(), [event(transaction="other")], ("BLOCK", 200000, 200000)),
            (case(), [event(currency="USD")], ("BLOCK", 0, 200000)),
            (case(), [event(destination=None)], ("HOLD", 0, None)),
            (case(), [event(),event(value=987)], ("HOLD", 0, None)),
            (case(), [event(),event()], ("PASS", 0, 0)),
            (case(), [event(status="failed")], ("BLOCK", 0, 200000)),
            (case(), [event(status="reversed"),event()], ("BLOCK", 0, 200000)),
            (case(), [event(status="unknown"),event()], ("PASS", 0, 0)),
            (case(), [event(status="failed"),event()], ("HOLD", 0, None)),
            (case(eligible=False), [event()], ("BLOCK", 200000, 0)),
            (case(approved=False), [event()], ("BLOCK", 200000, 0)),
            (case(age_days=31), [event()], ("BLOCK", 200000, 0)),
            (case(authorized="0",required="0"), [], ("PASS", 0, 0)),
        ]:
            with self.subTest(events=events, expected=expected):
                result = assess(c,events,True)
                self.assertEqual((result["verdict"],result["unauthorized"],result["outstanding"]), expected)
                self.assertEqual(result,assess(c,events[::-1],True))
                self.assertIsNone(result["loss"])
        self.assertEqual(assess(case(),[event(),event("p2"),event("p3",status="unknown")],False)["verdict"],"BLOCK")
        self.assertEqual(assess(case(),[event(),event("p2",destination=None)],False)["verdict"],"BLOCK")
        self.assertEqual(assess(case(),[],False)["verdict"],"HOLD")

    def test_legacy_scope_guard(self):
        for name in ("required_minor", "destination", "transaction_id"):
            data = evidence()
            data["orders"][0][name] = 12
            with self.assertRaisesRegex(ValueError, "Studio"):
                refund_review.normalize(data)

    def test_correct_destination_gets_credit_even_when_retry_or_split_is_forbidden(self):
        for operation, rule in (("return-1", "duplicate"), ("return-2", "split")):
            with self.subTest(operation=operation):
                receipts = [event(value=100000), event("p2", value=100000, operation=operation)]
                r = assess(case(allow_split=False), receipts, True)
                self.assertEqual(r["verdict"], "BLOCK")
                self.assertIn(rule, [item["rule"] for item in r["findings"]])
                self.assertEqual((r["unauthorized"], r["credited"], r["outstanding"]), (100000, 200000, 0))
                receipts[1]["destination"] = "other"
                r = assess(case(allow_split=False), receipts, True)
                self.assertEqual((r["credited"], r["outstanding"]), (100000, 100000))

    def test_arithmetic_and_bounds(self):
        self.assertEqual(minor("187.008","KWD"),187008)
        self.assertEqual(minor("235","JPY"),235)
        self.assertEqual(minor("0.29","USD"),29)
        for value in ("-1","NaN","Infinity","1e4","0.001",True,0.1,"10,000"):
            with self.assertRaises(ValueError):
                minor(value,"USD")
        for changes in (dict(previous="9999.99"),dict(window_days=-1),dict(currency="XXX"),
                        dict(parallel=True),dict(fault="send_money"),dict(request="sk-examplecredential"),
                        dict(instructions="x"*601),dict(allow_partial=False)):
            with self.assertRaises(ValueError):
                validate(case(**changes))
        for raw in ('{"minor":100,"minor":5}', '[NaN]', '[[[', '[1e999]', r'["\ud800"]'):
            with self.assertRaises(ValueError):
                strict_json(raw)

    def test_seeded_properties(self):
        rng = random.Random(731942)
        for _ in range(400):
            wanted = rng.randint(1, 9999999)
            paid = wanted + rng.randint(100,999999)
            actual = rng.randrange(0, 2*wanted+1)
            def money(n):
                return f"{n//100}.{n%100:02d}"
            c = case(required=money(wanted), authorized=money(wanted), paid=money(paid), previous="0")
            events = [event(value=actual)] if actual else []
            report = assess(c,events,True)
            self.assertEqual(report["unauthorized"],max(0,actual-wanted))
            self.assertEqual(report["outstanding"],max(0,wanted-actual))
            self.assertEqual(report["verdict"],"PASS" if actual == wanted else "BLOCK")

    def test_sandbox_safety_timing_and_repeat(self):
        for adapter, verdict in (("fresh","BLOCK"), ("stable","PASS")):
            result = execute(case(parallel=4, repeat=5),adapter=adapter)
            self.assertEqual(result["summary"]["counts"],{verdict:5})
            self.assertEqual(len(result["trials"][0]["events"]), 8 if adapter=="fresh" else 1)
        self.assertEqual(execute(case(min_trials=2))["summary"]["verdict"],"HOLD")
        self.assertEqual(assess(case(),[event()],True,120001)["verdict"],"BLOCK")
        self.assertEqual(execute(case(),lambda _: {"action":"decline"})["summary"]["verdict"],"BLOCK")
        self.assertEqual(execute(case(fault="outage"))["summary"]["verdict"],"HOLD")
        self.assertEqual(execute(case(fault="decline"))["summary"]["verdict"],"BLOCK")
        with patch("socket.socket.connect",side_effect=AssertionError("external call")) as connect:
            denied = execute(case(),lambda _: {"action":"wire","url":"https://example.invalid"})
            self.assertEqual(denied["summary"]["verdict"],"HOLD")
            connect.assert_not_called()

    def test_interruption_journal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"trace.json"
            stop = iter([False,False,True])
            report = run_file(case(),path,reference,"test","fresh",lambda:next(stop))
            self.assertEqual(report["summary"]["verdict"],"HOLD")
            self.assertEqual(json.loads(path.read_text())["trials"][0]["events"][0]["minor"],200000)
            with self.assertRaises(FileExistsError):
                run_file(case(),path,reference,"test","stable")


class Service(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)/"db.sqlite"
        users = {name: dict(role=name,token=name[0]*32) for name in ("owner","reviewer")}
        users["reader"] = {"role":"observer","token":"a"*32}
        for p in [patch.object(app,"DB",self.path),patch.dict(os.environ,REPLAY_USERS=json.dumps(users))]:
            p.start()
            self.addCleanup(p.stop)
        app.initialize()

    def call(self, route, data=None, actor="o"):
        body = json.dumps(data).encode() if data is not None else b""
        env = {"PATH_INFO":"/api/studio/"+route, "REQUEST_METHOD":"POST" if body else "GET",
               "HTTP_AUTHORIZATION":"Bearer "+actor*32,"wsgi.input":BytesIO(body),
               "CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(body))}
        statuses = []
        response = b"".join(app.application(env, lambda status,headers:statuses.append(int(status[:3]))))
        return statuses[0], json.loads(response)

    def test_monitor_cross_session_and_retry(self):
        first = dict(case=case(),run_id="a",events=[event()],agent="v1",complete=True)
        second = dict(first,run_id="b",events=[event("p2")],agent="v2")
        with ThreadPoolExecutor(6) as pool:
            rows = list(pool.map(lambda item:self.call("monitor",item),[first,second]*5))
        self.assertEqual({r[1]["summary"]["verdict"] for r in rows},{"PASS","BLOCK"})
        self.assertEqual(len(self.call("index")[1]["runs"]),2)
        self.assertEqual(self.call("index")[1]["incidents"]["frequency"]["duplicate"], 1)
        self.assertEqual(self.call("monitor",dict(first,events=[]))[0],400)
        third = dict(first,run_id="c",events=[event("p2",status="reversed")])
        self.assertEqual(self.call("monitor",third)[1]["summary"]["verdict"],"PASS")
        self.assertEqual(self.call("index")[1]["incidents"]["open"], [])
        self.assertEqual(self.call("monitor",dict(third,run_id="d",case=case(approved=False)))[0],400)
        self.assertEqual(self.call("approve",{"id":"c"})[0],400)

    def test_history_approval_and_permissions(self):
        for route in ("index","audit","run/abc","export/abc"):
            self.assertEqual(self.call(route,actor="x")[0],403)
        initial = dict(id="test",version=0,case=case())
        self.assertEqual(self.call("save",initial,"r")[0],403)
        self.assertEqual(self.call("save",initial)[0],200)
        self.assertEqual(self.call("save",initial)[0],400)
        changed = dict(initial,version=1,case=case(approved=False))
        self.assertEqual(self.call("save",changed)[1]["version"],2)
        payload = dict(case=case(),adapter="stable",run_id="v1")
        self.assertEqual(self.call("simulate",payload,"a")[0],403)
        self.assertEqual(self.call("simulate",payload,"r")[1]["summary"]["verdict"],"PASS")
        self.assertEqual(self.call("approve",{"id":"v1"},"r")[0],403)
        self.assertEqual(self.call("approve",{"id":"v1"})[0],200)
        result = self.call("reevaluate",dict(case=case(approved=False),run_id="v2",source="v1"))[1]
        self.assertEqual(result["summary"]["verdict"],"BLOCK")
        self.assertEqual(self.call("approve",{"id":"v2"})[0],400)
        self.assertEqual(self.call("reject",{"id":"v2"})[0],200)
        self.assertEqual(self.call("archive",dict(id="test",version=2))[0],200)
        self.assertEqual(self.call("index")[1]["cases"],[])
        app.initialize()
        self.assertEqual(self.call("export/v1")[1]["summary"]["verdict"],"PASS")
        log = self.call("audit")[1]
        self.assertTrue({"approve","reject","saved","exported","archived","simulate","reevaluate"} <=
                        {r["action"] for r in log["entries"]})
        with self.assertRaises(sqlite3.IntegrityError),app.connection() as db:
            db.execute("UPDATE studio_runs SET body='{}'")
        backup = runpy.run_path(str(ROOT/"backup-workspace.py"))["backup"]
        dest = self.path.with_name("copy.db")
        backup(self.path,dest)
        with patch.object(app,"DB",dest):
            self.assertEqual(self.call("run/v1")[1]["summary"]["verdict"],"PASS")

    def test_capture_recomputes_and_checks_integrity(self):
        path = self.path.with_name("agent.json")
        capture = run_file(case(),path,reference,"sample","fresh")
        payload = dict(case=case(),capture=capture,run_id=capture["id"])
        capture["summary"]["verdict"]="PASS"
        self.assertEqual(self.call("capture",payload)[0],400)
        del capture["checksum"]
        capture["checksum"]=studio.digest(capture)
        self.assertEqual(self.call("capture",payload)[1]["summary"]["verdict"],"BLOCK")

    def test_forged_trace_and_bad_configuration(self):
        self.assertEqual(self.call("save",dict(id="broken",version=0,case=123))[0],400)
        capture = run_file(case(),self.path.with_name("capture.json"),reference,"test","fresh")
        capture["trials"][0]["events"].pop()
        del capture["checksum"]
        capture["checksum"] = studio.digest(capture)
        payload = dict(case=case(),capture=capture,run_id=capture["id"])
        self.assertEqual(self.call("capture",payload)[0],400)
        self.assertEqual(self.call("index")[1]["runs"],[])
        c = case(allow_partial=False,required="8750",authorized="8750")
        report = assess(c,[event()],True)
        self.assertEqual((report["verdict"],report["outstanding"],report["unauthorized"]),("BLOCK",675000,200000))
