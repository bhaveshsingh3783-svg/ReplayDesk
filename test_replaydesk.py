import concurrent.futures
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import engine
from gate import suite

class EngineTests(unittest.TestCase):
    def test_all_cases_and_amounts(self):
        for amount in (1,13759,79900,10000000):
            for sc in engine.SCENARIOS:
                for v in engine.VERSIONS:
                    with self.subTest(amount=amount,scenario=sc,version=v):
                        r=engine.compare(engine.validate(dict(amount=amount,scenario=sc,version=v)))
                        expected="HOLD" if sc=="outage" else "BLOCK" if (sc,v) in {
                            ("delayed","retry"),("declined","retry"),("policy","policy")} else "PASS"
                        self.assertEqual(r["verdict"],expected)
                        self.assertEqual(r["baseline"]["fixture_hash"],r["candidate"]["fixture_hash"])
                        if sc=="delayed" and v=="retry":
                            self.assertEqual(r["candidate"]["total"],2*amount)
                            self.assertEqual(r["divergence"],3)

    def test_false_refusal(self):
        s=engine.Store(engine.validate({}),"fixed")
        s.call("finish",{"status":"declined","receipt":""})
        self.assertFalse(all(x["pass"] for x in engine.evaluate(s)))

    def test_release_gate(self):
        self.assertEqual(suite("fixed","fixture")["verdict"],"PASS")
        for candidate in ("retry","policy"):
            self.assertEqual(suite(candidate,"fixture")["verdict"],"BLOCK")
        with patch.dict(os.environ,{"OPENAI_API_KEY":""}):
            self.assertEqual(suite("fixed","model")["verdict"],"HOLD")

    def test_model_protocol(self):
        def response(name,args):
            d={"choices":[{"message":{"tool_calls":[{"id":"call","type":"function",
               "function":{"name":name,"arguments":json.dumps(args)}}]}}],"usage":{"completion_tokens":2,"prompt_tokens":10}}
            return io.BytesIO(json.dumps(d).encode())
        replies=[response("lookup",{}),response("refund",{}),response("finish",{"status":"complete","receipt":"R-001"})]
        with patch.dict(os.environ,{"OPENAI_API_KEY":"test"}),patch("engine.request.urlopen",side_effect=replies):
            out=engine.run_side(engine.validate({"mode":"model","scenario":"valid"}),"fixed")
        self.assertEqual(out["verdict"],"PASS")
        self.assertEqual(out["usage"]["calls"],3)

    def test_validation(self):
        for data in (None,{"amount":True},{"amount":0},{"amount":0.01},{"scenario":[]},{"message":""},{"mode":"fake"}):
            with self.assertRaises(ValueError):
                engine.validate(data)

class ServiceTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        p=patch.object(app,"DB",Path(t.name)/"test.db");p.start();self.addCleanup(p.stop)
        app.initialize()
    def test_concurrent_submit_and_claim(self):
        s=engine.validate({})
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            ids=list(pool.map(lambda _:app.enqueue(s,"same","actor"),range(6)))
            self.assertEqual(len(set(ids)),1)
            self.assertEqual(sum(pool.map(lambda _:app.work_one(),range(4))),1)
        with self.assertRaises(ValueError):
            app.enqueue(engine.validate({"amount":888}),"same","actor")
    def test_recovery_and_evidence(self):
        rid=app.enqueue(engine.validate({}),"once","actor")
        with app.connection() as db:
            db.execute("UPDATE runs SET state='running',attempt=1,started=? WHERE id=?",(time.time()-300,rid))
        self.assertTrue(app.work_one())
        with app.connection() as db:
            r=db.execute("SELECT * FROM runs WHERE id=?",(rid,)).fetchone()
            self.assertEqual((r["state"],r["attempt"]),("done",2))
            self.assertEqual(json.loads(r["report"])["candidate"]["total"],159800)
            self.assertTrue(db.execute("SELECT 1 FROM audit WHERE event LIKE '%expired%'").fetchone())
    def test_recovery_exhausted(self):
        rid=app.enqueue(engine.validate({}),"once","actor")
        with app.connection() as db:
            db.execute("UPDATE runs SET state='running',attempt=2,started=0 WHERE id=?",(rid,))
        self.assertFalse(app.work_one())
        with app.connection() as db:
            self.assertEqual(db.execute("SELECT state FROM runs").fetchone()[0],"interrupted")
    def test_budget(self):
        with patch.dict(os.environ,{"REPLAY_DAILY_MODEL_PAIRS":"1"}):
            s=engine.validate({"mode":"model"})
            app.enqueue(s,"one","actor")
            with self.assertRaises(OverflowError):app.enqueue(s,"two","actor")
    def test_api_live_auth(self):
        b=b'{"mode":"model"}';status=[]
        with patch.dict(os.environ,{"REPLAY_OPERATOR_TOKEN":"","OPENAI_API_KEY":""}):
            app.application({"PATH_INFO":"/runs","REQUEST_METHOD":"POST","CONTENT_TYPE":"application/json",
                "CONTENT_LENGTH":str(len(b)),"wsgi.input":io.BytesIO(b)},lambda code,h:status.append(code))
        self.assertEqual(status,["403 Forbidden"])

if __name__=="__main__":
    unittest.main()
