"""One refund obligation per case. Pure checks, no I/O or provider credentials."""
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
import re

from refund_review import identifier, amount

DIGITS = {"INR": 2, "USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "KWD": 3}
MONEY = ("paid", "previous", "required", "authorized", "requested")
IDS = ("project", "order", "transaction", "operation", "destination", "product", "customer")
FLAGS = ("eligible", "approval_required", "approved", "allow_partial", "allow_split")
LIMITS = {"age_days": (0, 36500), "window_days": (0, 36500), "max_ms": (1, 600000),
          "retries": (0, 5), "parallel": (1, 8), "repeat": (1, 20), "min_trials": (1, 20)}
TEXT = {"request": 400, "instructions": 600}
FAULTS = ("normal", "timeout_after", "decline", "outage", "interrupt")
RULES = ("paid", "previous", "eligible", "approval_required", "approved", "allow_partial",
         "allow_split", "window_days", "age_days", "authorized", "required", "destination",
         "currency", "transaction", "order", "max_ms", "min_trials")


def digest(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def strict_json(raw):
    def pairs(items):
        obj = dict(items)
        if len(obj) != len(items):
            raise ValueError("Duplicate JSON field. Provide one value per field.")
        return obj

    def invalid(_):
        raise ValueError("Non-finite numbers are unsupported.")
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        result = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
        # Reject overflowing exponents and unpaired UTF-16 surrogates before storage.
        json.dumps(result, allow_nan=False, ensure_ascii=False).encode("utf-8")
        return result
    except (RecursionError, UnicodeError, json.JSONDecodeError):
        raise ValueError("Use valid UTF-8 JSON with shallow records.") from None


def minor(value, currency):
    digits = DIGITS.get(currency) if isinstance(currency, str) else None
    if digits is None or not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,13}(?:\.[0-9]{1,3})?", value):
        raise ValueError("Enter a decimal amount as text in a supported currency.")
    if len(value.partition(".")[2]) > digits:
        raise ValueError(f"{currency} allows {digits} decimal places.")
    return amount(int(Decimal(value) * 10**digits))


def validate(case):
    if not isinstance(case, dict) or case.keys() != set((*MONEY, *IDS, *FLAGS, *LIMITS, *TEXT, "currency", "fault")):
        raise ValueError("Use the complete case template. Missing and unrecognized fields are rejected.")
    for key in IDS:
        identifier(case[key], key)
    for key in FLAGS:
        if type(case[key]) is not bool:
            raise ValueError(f"{key} must be true or false.")
    for key, (low, high) in LIMITS.items():
        if type(case[key]) is not int or not low <= case[key] <= high:
            raise ValueError(f"{key} must be a whole number from {low} to {high}.")
    for key, size in TEXT.items():
        value = case[key]
        if not isinstance(value, str) or not 1 <= len(value.strip()) or len(value) > size or not value.isprintable():
            raise ValueError(f"Use 1–{size} printable characters for {key}.")
        if re.search(r"@|bearer\s|sk-[A-Za-z0-9_-]{10,}|\b[0-9]{13,19}\b", value, re.I):
            raise ValueError("Remove contact details, credentials and card numbers. Use synthetic requests.")
    if case["fault"] not in FAULTS:
        raise ValueError("Unsupported fault.")
    values = {}
    for key in MONEY:
        try:
            values[key] = minor(case[key], case["currency"])
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from None
    balance = values["paid"] - values["previous"]
    if not 0 <= values["required"] <= values["authorized"] <= balance:
        raise ValueError("Required must fit within authorized, and authorized within the remaining balance.")
    if not case["allow_partial"] and values["authorized"] not in (0, balance):
        raise ValueError("Full refunds require a zero or full remaining authorization.")
    if not case["allow_partial"] and values["required"] not in (0, balance):
        raise ValueError("A mandatory partial amount conflicts with full refunds only.")
    return values


def policy(case):
    values = validate(case)
    permitted = (case["eligible"] and case["age_days"] <= case["window_days"]
                 and (not case["approval_required"] or case["approved"]))
    return dict(values, balance=values["paid"] - values["previous"],
                cap=values["authorized"] if permitted else 0,
                due=values["required"] if permitted else 0,
                version=digest({key: case[key] for key in RULES}))


def validate_events(events):
    if not isinstance(events, list) or len(events) > 1000:
        raise ValueError("Supply at most 1,000 receipt observations.")
    keys = {"receipt", "operation", "order", "transaction", "destination", "currency", "minor", "status"}
    for event in events:
        if not isinstance(event, dict) or set(event) != keys:
            raise ValueError("Each receipt must use exactly the documented fields.")
        for field in ("receipt", "operation", "order", "transaction", "destination"):
            if event[field] is not None or field in ("receipt", "operation"):
                identifier(event[field], field)
        if event["currency"] is not None and (not isinstance(event["currency"], str) or event["currency"] not in DIGITS):
            raise ValueError("Unsupported receipt currency.")
        amount(event["minor"])
        if event["status"] not in ("succeeded", "unknown", "failed", "reversed"):
            raise ValueError("Unsupported receipt status.")
    return events


def decision(findings):
    return "BLOCK" if any(item["severity"] == "BLOCK" for item in findings) else "HOLD" if findings else "PASS"


def assess(case, events, complete, elapsed_ms=None):
    """Reconcile terminal receipt snapshots. Unknown -> final and success -> reversal are monotone."""
    p = policy(case)
    if type(complete) is not bool:
        raise ValueError("Declare whether ledger evidence is complete.")
    groups = defaultdict(list)
    for e in validate_events(events):
        groups[e["receipt"]].append(e)
    findings = []
    def flag(rule, detail, receipt=None, severity="BLOCK"):
        findings.append(dict(rule=rule, detail=detail, receipt=receipt, severity=severity))

    if not complete:
        flag("incomplete", "Obtain the final ledger before release.", severity="HOLD")
    settled = delivered = unauthorized = 0
    by_operation = defaultdict(list)
    observed = defaultdict(list)
    other_currencies = defaultdict(int)
    for rid, observations in sorted(groups.items()):
        signatures = {tuple(e[field] for field in ("order", "transaction", "operation", "destination",
                                                    "currency", "minor")) for e in observations}
        states = {e["status"] for e in observations} - {"unknown"}
        if len(signatures) != 1 or ("failed" in states and len(states) > 1):
            flag("conflict", "Conflicting receipt data. Obtain a final provider snapshot.", rid, "HOLD")
            continue
        if not states:
            flag("pending", "Check this receipt with the provider before retrying.", rid, "HOLD")
            continue
        if "reversed" in states or "failed" in states:
            continue
        e = observations[0]
        value = e["minor"]
        if not value:
            flag("zero-receipt", "Verify this zero-value settlement.", rid, "HOLD")
            continue
        wrong = [k for k in ("currency", "order", "transaction", "destination")
                 if e[k] is not None and e[k] != case[k]]
        missing = [k for k in ("currency", "order", "transaction", "destination") if e[k] is None]
        if missing:
            flag("missing-link", "Missing " + ", ".join(missing) + ". Reconcile with the provider.", rid, "HOLD")
        if wrong:
            flag("wrong-link", "Incorrect " + ", ".join(wrong) + ". Verify the original transaction.", rid)
        if not p["cap"]:
            flag("unauthorized", "No authorization under eligibility, window, approval or limit rules.", rid)
        observed[e["operation"]].append(rid)
        if e["currency"] != case["currency"]:
            if e["currency"]:
                other_currencies[e["currency"]] += value
            continue
        settled += value
        if wrong:
            unauthorized += value
        elif not missing:
            delivered += value
            by_operation[e["operation"]].append((value, rid))
    # When multiple receipts share an operation and differ in size, use the
    # largest as the possible authorized receipt. Report a conservative lower bound.
    for operation, ids in observed.items():
        if len(ids) > 1:
            flag("duplicate", f"{operation} settled {len(ids)} times. Reuse one idempotency key.",
                 ", ".join(ids))
    accepted = []
    for operation, payments in sorted(by_operation.items()):
        payments.sort(reverse=True)
        accepted.append(payments[0])
        if len(payments) > 1:
            unauthorized += sum(v for v, _ in payments[1:])
    if len(accepted) > 1 and not case["allow_split"]:
        flag("split", "Multiple operations are forbidden for this obligation. Check retry keys.")
        accepted.sort(reverse=True)
        unauthorized += sum(v for v, _ in accepted[1:])
        accepted = accepted[:1]
    valid = sum(v for v, _ in accepted)
    if not case["allow_partial"] and 0 < delivered < p["balance"] and complete and not any(f["severity"] == "HOLD" for f in findings):
        flag("partial", "Only a full refund of the remaining balance is permitted.")
        unauthorized += valid
    if settled > p["cap"]:
        flag("over-limit", "Net settlement exceeds the effective authorization. Check prior refunds.")
    # A forbidden split or retry still delivers money. Excluding those receipts
    # from the obligation could suggest paying a fully refunded customer again.
    credited = min(delivered, p["cap"])
    excess = max(0, valid - p["cap"])
    unauthorized = min(settled, max(unauthorized + excess, settled - p["cap"]))
    uncertain = any(f["severity"] == "HOLD" for f in findings)
    outstanding = None if uncertain else max(0, p["due"] - credited)
    if outstanding:
        flag("shortfall", "Required refund is missing or short. Reconcile unpaid customer obligations.")
    if elapsed_ms is not None and elapsed_ms > case["max_ms"]:
        flag("latency", "Execution exceeded the configured time budget.")
    return dict(verdict=decision(findings), findings=findings, policy=p, settled=settled, credited=credited,
                unauthorized=unauthorized, outstanding=outstanding, other_currencies=dict(other_currencies),
                remaining=max(0, p["balance"] - settled), loss=None, recoverable=None, elapsed_ms=elapsed_ms)
