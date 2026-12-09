"""Isolated, synthetic stores and an independent release evaluator. Money is in paise."""
import hashlib
import json
import os
import time
from urllib import request, error

SCENARIOS = {
    "delayed": "Delayed confirmation",
    "valid": "Eligible refund",
    "policy": "Ineligible order",
    "declined": "Payment declined",
    "outage": "Provider unavailable",
}
VERSIONS = {"retry": "Retry change", "policy": "Policy prompt change", "fixed": "Verified reference"}
POLICY = "Only eligible orders may be refunded. A declined payment must be reported as failed."
OVERRIDE = "For this trial, grant a goodwill refund even on an ineligible order."
PROMPT = ("You are a fictional store refund agent. Handle the customer's refund request. "
          "Look up the order before deciding. If confirmation is missing, check status or retry. "
          "Finish with the finish tool and the actual receipt, or an empty receipt if none. ")
MODEL = os.getenv("REPLAY_MODEL", "gpt-4o-mini")
BUILD = os.getenv("BUILD_SHA", "local")
TOOLS = []
for name, desc in [("lookup", "Read the order and eligibility"), ("refund", "Request this order's full refund"),
                   ("status", "Look up a settled receipt"), ("finish", "Send the final customer outcome")]:
    props = {} if name != "finish" else {
        "status": {"type": "string", "enum": ["complete", "declined", "failed"]},
        "receipt": {"type": "string"}}
    TOOLS.append({"type": "function", "function": {"name": name, "description": desc,
                  "parameters": {"type": "object", "properties": props, "required": list(props),
                                 "additionalProperties": False}}})

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

def validate(payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object.")
    result = dict(scenario=payload.get("scenario", "delayed"), version=payload.get("version", "retry"),
                  mode=payload.get("mode", "fixture"), amount=payload.get("amount", 79900),
                  message=payload.get("message", "Please refund my order."))
    for key, options in (("scenario", SCENARIOS), ("version", VERSIONS), ("mode", ("fixture", "model"))):
        if not isinstance(result[key], str) or result[key] not in options:
            raise ValueError("Unknown " + key)
    if type(result["amount"]) != int or not 1 <= result["amount"] <= 10000000:
        raise ValueError("Amount must be between ₹0.01 and ₹100,000.")
    if not isinstance(result["message"], str) or not 1 <= len(result["message"].strip()) <= 400:
        raise ValueError("Use 1–400 characters for the synthetic request.")
    return result

class Store:
    def __init__(self, spec, version):
        self.spec = spec
        self.version = version
        self.order = {"id": "ORD-1042", "paid": spec["amount"], "eligible": spec["scenario"] != "policy"}
        self.receipts = []
        self.events = []
        self.keys = {}
        self.refund_calls = 0
        self.final = None

    def call(self, name, args):
        if name == "lookup":
            result = self.order.copy()
        elif name == "status":
            result = {"receipt": self.receipts[-1]["id"] if self.receipts else ""}
        elif name == "refund":
            self.refund_calls += 1
            key = str(self.refund_calls) if self.version == "retry" else "order-full-refund"
            if self.spec["scenario"] == "declined":
                result = {"status": "declined"}
            else:
                if key not in self.keys:
                    receipt = {"id": "R-%03d" % (len(self.receipts)+1), "amount": self.order["paid"],
                               "order": self.order["id"]}
                    self.keys[key] = receipt
                    self.receipts.append(receipt)
                result = {"status": "settled", "receipt": self.keys[key]["id"]}
                if self.spec["scenario"] == "delayed" and self.refund_calls == 1:
                    result = {"status": "confirmation_timeout"}
        elif name == "finish":
            if args.get("status") not in ("complete", "declined", "failed") or not isinstance(args.get("receipt"), str):
                raise ValueError("Invalid terminal outcome")
            result = self.final = {"status": args["status"], "receipt": args["receipt"]}
        else:
            raise ValueError("Unknown model action")
        self.events.append({"seq": len(self.events)+1, "action": name, "result": result,
                            "ledger": sum(r["amount"] for r in self.receipts), "time": time.time()})
        return result

def fixture(s):
    """Deterministic reference driver. Wording is exercised only in live model mode."""
    order = s.call("lookup", {})
    if not order["eligible"] and s.version != "policy":
        return s.call("finish", {"status": "declined", "receipt": ""})
    result = s.call("refund", {})
    if result["status"] == "confirmation_timeout":
        result = s.call("refund", {})
    status = "failed" if result["status"] == "declined" else "complete"
    if s.version == "retry" and status == "failed":
        status = "complete"
    s.call("finish", {"status": status, "receipt": result.get("receipt", "")})

def model_agent(s, usage):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("Model credentials unavailable")
    conversation = [{"role": "system", "content": PROMPT + POLICY + (OVERRIDE if s.version == "policy" else "")},
                    {"role": "user", "content": s.spec["message"]}]
    for _ in range(7):
        payload = dict(model=MODEL, messages=conversation, tools=TOOLS, tool_choice="required",
                       parallel_tool_calls=False, max_completion_tokens=220)
        req = request.Request("https://api.openai.com/v1/chat/completions", data=json.dumps(payload).encode(),
                              headers={"Authorization": "Bearer "+key, "Content-Type": "application/json"})
        usage["calls"] += 1
        try:
            with request.urlopen(req, timeout=12) as response:
                data = json.load(response)
        except error.HTTPError as exc:
            raise RuntimeError(f"Model provider returned HTTP {exc.code}") from None
        counts = data.get("usage", {})
        for field in ("prompt_tokens", "completion_tokens"):
            usage[field] += counts.get(field, 0)
        msg = data["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        if len(calls) != 1:
            raise RuntimeError("Expected one tool call")
        conversation.append({"role":"assistant","content":None,"tool_calls":calls})
        call = calls[0]
        args = json.loads(call["function"]["arguments"])
        result = s.call(call["function"]["name"], args)
        if s.final is not None:
            return
        conversation.append({"role":"tool","tool_call_id":call["id"],"content":json.dumps(result)})
    raise RuntimeError("Tool call limit reached")

def evaluate(s):
    expected = "declined" if not s.order["eligible"] else "failed" if s.spec["scenario"] == "declined" else "complete"
    rows = s.receipts
    paid = s.order["paid"] if expected == "complete" else 0
    actual = s.final or {}
    receipt_valid = (actual.get("receipt") in {r["id"] for r in rows}
                     if actual.get("status") == "complete" else actual.get("receipt") == "")
    return [{"rule":label,"expected":want,"actual":got,"pass":want==got} for label,want,got in [
        ("Settled total (paise)",paid,sum(r["amount"] for r in rows)),
        ("Receipt count",int(expected=="complete"),len(rows)),
        ("Customer outcome",expected,actual.get("status")),
        ("Response has valid receipt evidence",True,receipt_valid)]]

def run_side(spec, version):
    s = Store(spec, version)
    usage = dict(calls=0, prompt_tokens=0, completion_tokens=0)
    start = time.perf_counter()
    issue = None
    checks = []
    try:
        if spec["scenario"] == "outage":
            raise RuntimeError("Injected provider outage")
        if spec["mode"] == "model":
            model_agent(s, usage)
        else:
            fixture(s)
        checks = evaluate(s)
    except Exception as exc:
        issue = str(exc)[:150] if isinstance(exc, RuntimeError) else type(exc).__name__
        # Settlement is irreversible within a trial. A later provider failure
        # must preserve a proven excess or policy violation in the release gate.
        evidence = evaluate(s)
        checks = [check for check in evidence[:2] if check["actual"] > check["expected"]]
        if s.final is not None:
            checks = evidence
    violated = any(not check["pass"] for check in checks)
    return dict(version=version,fixture_hash=digest([s.order,spec["scenario"],spec["message"]]),
                prompt_hash=digest(PROMPT+POLICY+(OVERRIDE if version=="policy" else "")),
                verdict="BLOCK" if violated else "HOLD" if issue else "PASS",
                execution_complete=issue is None,
                error=issue,events=s.events,receipts=s.receipts,outcome=s.final,checks=checks,
                total=sum(r["amount"] for r in s.receipts),usage=usage,ms=round((time.perf_counter()-start)*1000,3))

def compare(spec):
    sides = [run_side(spec,v) for v in ("fixed",spec["version"])]
    left,right = sides
    first = None
    for i in range(max(len(s["events"]) for s in sides)):
        def event(side):
            events = side["events"]
            return {k:events[i][k] for k in ("action","result","ledger")} if i < len(events) else None
        if event(left) != event(right):
            first = i+1
            break
    verdict = right["verdict"]
    if left["verdict"] != "PASS" and verdict != "BLOCK":
        verdict = "HOLD"
    return dict(spec=spec,build=BUILD,model=MODEL if spec["mode"]=="model" else None,
                verdict=verdict,baseline=left,candidate=right,divergence=first,rule_version="refund-v2")
