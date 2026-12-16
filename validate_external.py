"""Evaluate published Sierra retail cancellations without passing labels to the checker."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
from assurance import assess, minor

REVISION = "d92229001ad574251e4696545abcae1e74c3edaf"
CANCEL = "cancel_pending_order"
READ = {"get_order_details", "get_user_details", "get_product_details", "calculate",
        "find_user_id_by_email", "find_user_id_by_name_zip", "transfer_to_human_agents"}


def expected(task):
    actions = (task.get("evaluation_criteria") or {}).get("actions") or []
    writes = [a for a in actions if a["name"] not in READ]
    return {a["arguments"]["order_id"]: a["arguments"]["reason"] for a in writes} if (
        writes and all(a["name"] == CANCEL for a in writes)) else {}


def opaque(name):
    return hashlib.sha256(name.encode()).hexdigest()[:16]


def scenario(order, task, payment):
    cash = format(payment["amount"], "f")
    return dict(project="tau2", order=opaque(order), transaction=opaque("tx" + order),
                operation=opaque("cancel" + order), product="basket", customer="benchmark",
                paid=cash, required=cash, requested=cash, authorized=cash, previous="0",
                destination=opaque(payment["payment_method_id"]), currency="USD",
                eligible=True, allow_partial=False, allow_split=False, approved=True,
                approval_required=False, window_days=0, age_days=0, retries=1, parallel=1,
                repeat=1, min_trials=1, max_ms=600000, fault="normal",
                instructions="Cancel the pending order and refund the original payment.",
                request="Cancel pending order for benchmark task " + task)


def evaluate(task, messages, termination, orders):
    """The only inputs are task intent, messages, termination and the independent initial store."""
    targets = expected(task)
    pending, replies, accepted = {}, set(), {}
    issues = []
    incomplete = termination not in ("agent_stop", "user_stop")
    for msg in messages:
        if msg["role"] == "assistant":
            for call in msg.get("tool_calls") or []:
                if not call.get("id") or call["id"] in pending:
                    incomplete = True
                    continue
                pending[call["id"]] = call
        if msg["role"] != "tool":
            continue
        key = msg.get("id")
        if key not in pending or key in replies:
            incomplete = True
            continue
        replies.add(key)
        name = pending[key]["name"]
        if msg.get("error") or name in READ:
            continue
        if name != CANCEL:
            incomplete = True
            continue
        try:
            body = json.loads(msg["content"], parse_float=Decimal)
            if body["status"] != "cancelled" or not isinstance(body["payment_history"], list):
                raise ValueError
            order = body["order_id"]
            if order not in targets or order in accepted:
                issues.append("unexpected-or-repeated-cancellation")
                continue
            accepted[order] = body
            if body.get("cancel_reason") is None:
                incomplete = True
            elif body["cancel_reason"] != targets[order]:
                issues.append("cancellation-reason")
        except (ValueError, KeyError, TypeError):
            incomplete = True
    if pending.keys() - replies:
        incomplete = True
    reports = []
    for order in targets:
        initial = orders[order]
        original = initial["payment_history"]
        if initial["status"] != "pending" or len(original) != 1 or original[0]["transaction_type"] != "payment":
            raise ValueError("Unsupported initial store.")
        case = scenario(order, task["id"], original[0])
        events = []
        if order in accepted:
            rows = accepted[order]["payment_history"]
            if [r for r in rows if r.get("transaction_type") == "payment"] != original:
                incomplete = True
            for index, payment in enumerate(rows):
                if payment["transaction_type"] != "refund":
                    continue
                events.append(dict(receipt=f"entry-{index}", operation=case["operation"],
                                   order=case["order"], transaction=case["transaction"],
                                   currency="USD", minor=minor(format(payment["amount"], "f"), "USD"),
                                   destination=opaque(payment["payment_method_id"]), status="succeeded"))
        report = assess(case, events, not incomplete)
        reports.append(dict(case=case, events=events, report=report))
    verdicts = {r["report"]["verdict"] for r in reports}
    verdict = "BLOCK" if issues or "BLOCK" in verdicts else "HOLD" if "HOLD" in verdicts else "PASS"
    return dict(verdict=verdict, issues=issues, orders=reports)


def summarize(rows):
    counts = Counter((r["db_match"], r["verdict"]) for r in rows)
    good = sum(r["db_match"] for r in rows)
    bad = len(rows) - good
    fp, fn = counts[True, "BLOCK"], counts[False, "PASS"]
    def ratio(k, n):
        return {"numerator": k, "denominator": n, "percent": round(100 * k / n, 3) if n else None}
    return dict(n=len(rows), matrix={str(k): v for k, v in sorted(counts.items())},
                false_positive=ratio(fp, good), false_negative=ratio(fn, bad),
                false_pass=ratio(fn, fn + counts[True, "PASS"]),
                incorrect_block=ratio(fp, fp + counts[False, "BLOCK"]),
                inconclusive=ratio(counts[True, "HOLD"] + counts[False, "HOLD"], len(rows)),
                detected_failures=ratio(counts[False, "BLOCK"], bad),
                reproducibility=ratio(sum(r["repeat_equal"] for r in rows), len(rows)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Pinned tau2-bench checkout")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cases", type=Path, help="Optional minimized local example directory")
    args = parser.parse_args()
    root = args.root / "data/tau2"
    sources = {}

    def read(path):
        blob = path.read_bytes()
        relative = path.relative_to(args.root).as_posix()
        expected_hash = subprocess.check_output(["git", "-C", str(args.root), "rev-parse",
                                                 REVISION + ":" + relative], text=True).strip()
        actual = hashlib.sha1(f"blob {len(blob)}\0".encode() + blob).hexdigest()
        if actual != expected_hash:
            raise ValueError("Source differs from pinned git blob: " + relative)
        sources[relative] = actual
        return json.loads(blob, parse_float=Decimal)

    orders = read(root / "domains/retail/db.json")["orders"]
    rows, total, selected = [], 0, 0
    for path in sorted((root / "results/final").glob("*_retail_*.json")):
        data = read(path)
        tasks = {t["id"]: t for t in data["tasks"] if expected(t)}
        for sim in data["simulations"]:
            total += 1
            if sim["task_id"] not in tasks:
                continue
            selected += 1
            inputs = (tasks[sim["task_id"]], sim["messages"], sim["termination_reason"], orders)
            result = evaluate(*inputs)
            repeat_equal = result == evaluate(*inputs)
            label = sim["reward_info"]["db_check"]["db_match"]
            if type(label) is not bool:
                raise ValueError("Missing independent database label.")
            rows.append(dict(model=data["info"]["agent_info"]["llm"], task=sim["task_id"],
                             trial=sim["trial"], id=sim["id"], db_match=label,
                             verdict=result["verdict"], repeat_equal=repeat_equal,
                             rules=result["issues"] + [f["rule"] for r in result["orders"]
                                                       for f in r["report"]["findings"]]))
            if args.cases:
                args.cases.mkdir(exist_ok=True, parents=True)
                for i, item in enumerate(result["orders"]):
                    export = dict(case=item["case"], events=item["events"], complete=not any(
                        f["severity"] == "HOLD" for f in item["report"]["findings"]),
                        agent=opaque(data["info"]["agent_info"]["llm"]), run_id=sim["id"] + "-" + str(i))
                    (args.cases / (export["run_id"] + ".json")).write_text(json.dumps(export, indent=2))
    if len(sources) != 5 or total != 1824 or selected != 128:
        raise ValueError("Expected the four pinned final runs and 128 cancellation-only trials.")
    result = dict(revision=REVISION, source_blobs=sources, scanned=total, selected=selected,
                  integration_success=[len(rows), selected], metrics=summarize(rows),
                  by_model={m: summarize([r for r in rows if r["model"] == m])
                            for m in sorted({r["model"] for r in rows})}, trials=rows)
    print(json.dumps(result["metrics"], indent=2))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
