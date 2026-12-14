"""Deterministic review of developer-supplied refund ledger evidence."""
import hashlib
import hmac
import json
import os
import re
import time
from urllib.parse import urlsplit

POLICY = "refund-ledger-v1"


def identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise ValueError(label + " must use 1-80 letters, digits, underscores or hyphens. Use opaque IDs.")
    return value


def amount(value):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError("Amounts must be integer minor units between 0 and 1000000000000.")
    return value


def normalize(data):
    if not isinstance(data, dict) or data.get("schema") != "replaydesk.refunds.v1":
        raise ValueError("Expected schema replaydesk.refunds.v1. Download the integration example.")
    def check_scope(record):
        unsupported = {"required", "required_minor", "authorized", "authorized_minor", "destination",
                       "payment_method", "transaction", "transaction_id", "previous_minor",
                       "currency", "approval_required", "approved", "paid_minor", "policy"}
        if unsupported.intersection(record):
            raise ValueError("This limited v1 checker cannot evaluate those financial fields. Use Refund Studio.")
    check_scope({k: v for k, v in data.items() if k != "currency"})
    project = identifier(data.get("project"), "Project")
    run = identifier(data.get("run_id"), "Run ID")
    currency = data.get("currency")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Currency must be a three-letter uppercase code.")
    if type(data.get("complete")) is not bool:
        raise ValueError("Set complete to true only for a complete ledger export.")
    orders, events = data.get("orders"), data.get("events")
    if not isinstance(orders, list) or not 1 <= len(orders) <= 1000:
        raise ValueError("Provide between 1 and 1000 orders.")
    if not isinstance(events, list) or len(events) > 5000:
        raise ValueError("Provide an events array with at most 5000 records.")
    normalized_orders, seen = [], set()
    for order in orders:
        if not isinstance(order, dict):
            raise ValueError("Each order must be an object.")
        check_scope(order)
        key = identifier(order.get("order_id"), "Order ID")
        if key in seen or type(order.get("eligible")) is not bool:
            raise ValueError("Orders need unique IDs and boolean eligibility.")
        seen.add(key)
        normalized_orders.append(dict(order_id=key, limit_minor=amount(order.get("limit_minor")), eligible=order["eligible"]))
    normalized_events, event_ids = [], set()
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Each event must be an object.")
        check_scope(event)
        key = identifier(event.get("event_id"), "Event ID")
        order = identifier(event.get("order_id"), "Order ID")
        if key in event_ids or order not in seen:
            raise ValueError("Events need unique IDs and a declared order.")
        event_ids.add(key)
        status = event.get("status")
        if status not in ("succeeded", "failed", "unknown", "blocked"):
            raise ValueError("Event status must be succeeded, failed, unknown or blocked.")
        receipt = event.get("receipt_id")
        if status == "succeeded":
            receipt = identifier(receipt, "Receipt ID for successful settlement")
        else:
            receipt = None
        normalized_events.append(dict(event_id=key, order_id=order,
                                      operation_id=identifier(event.get("operation_id"), "Operation ID"),
                                      receipt_id=receipt, status=status, amount_minor=amount(event.get("amount_minor"))))
    return dict(schema=data["schema"], project=project, run_id=run, currency=currency,
                complete=data["complete"], orders=normalized_orders, events=normalized_events)


def analyze(data):
    orders = {order["order_id"]: order for order in data["orders"]}
    totals = dict.fromkeys(orders, 0)
    receipts, operations, findings = {}, {}, []
    for index, event in enumerate(data["events"]):
        base = dict(event_id=event["event_id"], position=index + 1, order_id=event["order_id"])
        if event["status"] == "unknown":
            findings.append(dict(base, severity="HOLD", rule="unknown-settlement", explanation="Settlement is unknown. Reconcile this operation with the payment provider before retrying."))
        if event["status"] != "succeeded":
            continue
        receipt = event["receipt_id"]
        signature = (event["order_id"], event["operation_id"], event["amount_minor"])
        if receipt in receipts:
            if receipts[receipt] != signature:
                findings.append(dict(base, severity="HOLD", rule="conflicting-receipt", explanation="The same receipt has conflicting fields. Obtain authoritative ledger evidence."))
            continue
        receipts[receipt] = signature
        order = orders[event["order_id"]]
        totals[event["order_id"]] += event["amount_minor"]
        operation = (event["order_id"], event["operation_id"])
        if operation in operations:
            findings.append(dict(base, severity="BLOCK", rule="duplicate-operation", explanation="One logical refund operation produced distinct settlement receipts. Reuse a stable provider idempotency key across retries."))
        operations[operation] = receipt
        if event["amount_minor"] > 0 and not order["eligible"]:
            findings.append(dict(base, severity="BLOCK", rule="ineligible-refund", explanation="Money settled for an order marked ineligible. Enforce eligibility at the refund adapter boundary."))
        if totals[event["order_id"]] > order["limit_minor"]:
            findings.append(dict(base, severity="BLOCK", rule="refund-limit", explanation="Confirmed settlements exceed the authorized cumulative refund limit. Enforce the remaining limit before settlement."))
    if not data["complete"]:
        findings.append(dict(severity="HOLD", rule="incomplete-export", explanation="The export is incomplete. Additional settlements may be missing."))
    verdict = "BLOCK" if any(f["severity"] == "BLOCK" for f in findings) else "HOLD" if findings else "PASS"
    return dict(policy=POLICY, verdict=verdict, currency=data["currency"], findings=findings,
                settled_minor=sum(totals.values()),
                excess_minor=sum(max(0, totals[key] - (order["limit_minor"] if order["eligible"] else 0)) for key, order in orders.items()),
                orders=[dict(order, settled_minor=totals[key]) for key, order in orders.items()],
                events=data["events"], coverage="Declared orders and supplied receipts only. PASS establishes these ledger invariants.")


def replay(data):
    """Counterfactual adapter policy. This never calls a payment system or model."""
    orders = {order["order_id"]: order for order in data["orders"]}
    spent = dict.fromkeys(orders, 0)
    operations, receipts, corrected, changes = set(), {}, [], []
    for event in data["events"]:
        item = dict(event)
        if event["status"] == "succeeded":
            order = orders[event["order_id"]]
            operation = (event["order_id"], event["operation_id"])
            signature = (event["order_id"], event["operation_id"], event["amount_minor"])
            if event["receipt_id"] in receipts:
                # Preserve duplicate observations and contradictions for the evaluator.
                prior_signature, prior_status = receipts[event["receipt_id"]]
                if signature == prior_signature and prior_status == "blocked":
                    item.update(status="blocked", receipt_id=None)
                corrected.append(item)
                continue
            reason = None
            if operation in operations:
                reason = "Stable operation key suppressed a second settlement."
            elif not order["eligible"]:
                reason = "Eligibility policy blocked settlement."
            elif spent[event["order_id"]] + event["amount_minor"] > order["limit_minor"]:
                reason = "Cumulative refund limit blocked settlement."
            if reason:
                item.update(status="blocked", receipt_id=None)
                changes.append(dict(event_id=event["event_id"], reason=reason, amount_minor=event["amount_minor"]))
            else:
                spent[event["order_id"]] += event["amount_minor"]
                operations.add(operation)
            receipts[event["receipt_id"]] = (signature, item["status"])
        corrected.append(item)
    result = analyze(dict(data, events=corrected))
    # Conflicting source evidence cannot be repaired by a counterfactual filter.
    conflicts = [f for f in analyze(data)["findings"] if f["rule"] == "conflicting-receipt"]
    if conflicts:
        result["findings"].extend(conflicts)
        if result["verdict"] == "PASS":
            result["verdict"] = "HOLD"
    return dict(mode="Sandbox policy replay", changes=changes, result=result,
                boundary="Re-evaluates recorded settlements under adapter guards. External systems and the agent are never executed. Historical money movement remains unchanged.")


def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, project TEXT, run_id TEXT, created REAL, payload TEXT, report TEXT, UNIQUE(project,run_id))")


def authorized(env):
    token = os.getenv("REPLAY_WORKSPACE_TOKEN", "")
    if token:
        return hmac.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(), ("Bearer " + token).encode())
    if os.getenv("REPLAY_USERS"):
        return False
    raw_host = env.get("HTTP_HOST", "")
    if not re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(:[0-9]{1,5})?", raw_host, re.I):
        return False
    host = urlsplit("//" + raw_host).hostname
    return host in ("127.0.0.1", "localhost", "::1") and os.getenv("HOST", "127.0.0.1") in ("127.0.0.1", "localhost", "::1") and env.get("REMOTE_ADDR") in ("127.0.0.1", "::1")


def api(env, send, connection):
    if not authorized(env):
        return send("403 Forbidden", {"error": "Enter the workspace token. Hosted installations require REPLAY_WORKSPACE_TOKEN."})
    path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
    if path == "/api/reviews" and method == "POST":
        if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
            return send("415 Unsupported Media Type", {"error": "Upload JSON."})
        size = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= 1024 * 1024:
            return send("413 Payload Too Large", {"error": "Use a JSON export up to 1 MB."})
        from assurance import strict_json
        data = normalize(strict_json(env["wsgi.input"].read(size)))
        payload = json.dumps(data, sort_keys=True)
        key = hashlib.sha256(payload.encode()).hexdigest()
        report = analyze(data)
        with connection() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT id,report FROM reviews WHERE project=? AND run_id=?", (data["project"], data["run_id"])).fetchone()
            if old and old[0] != key:
                return send("409 Conflict", {"error": "This run ID already has different evidence. Use a new run ID for a corrected execution."})
            if old:
                report = json.loads(old["report"])
            else:
                if db.execute("SELECT count(*) FROM reviews").fetchone()[0] >= 1000:
                    return send("429 Too Many Requests", {"error": "Workspace storage limit reached (1000 reviews). Export and archive the database before adding more."})
                db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?)", (key, data["project"], data["run_id"], time.time(), payload, json.dumps(report)))
        return send("200 OK", dict(id=key, project=data["project"], run_id=data["run_id"], report=report))
    if path == "/api/reviews" and method == "GET":
        with connection() as db:
            rows = db.execute("SELECT id,project,run_id,created,json_extract(report,'$.verdict') AS verdict FROM reviews ORDER BY created DESC LIMIT 100").fetchall()
        return send("200 OK", {"reviews": [dict(row) for row in rows]})
    match = re.fullmatch(r"/api/reviews/([a-f0-9]{64})(/replay)?", path)
    if match and method == ("POST" if match[2] else "GET"):
        with connection() as db:
            row = db.execute("SELECT * FROM reviews WHERE id=?", (match[1],)).fetchone()
        if row:
            if match[2]:
                return send("200 OK", replay(json.loads(row["payload"])))
            return send("200 OK", dict(id=row["id"], project=row["project"], run_id=row["run_id"], report=json.loads(row["report"])))
    return send("404 Not Found", {"error": "Review not found."})
