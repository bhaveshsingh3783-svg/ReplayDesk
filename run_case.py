"""Run a test case against an isolated refund adapter. Exit PASS 0, BLOCK 1 or HOLD 2."""
import argparse
import json
import os
from pathlib import Path
import sys
import uuid

from assurance import assess, digest, strict_json, validate
from sandbox import execute, reference, local_model, MODEL, now


def run_file(case, output, agent, version, adapter, cancellation=None):
    validate(case)
    header = dict(case=case, adapter=adapter, agent=version, started=now(), id=uuid.uuid4().hex,
                  actor=os.getenv("REPLAY_ACTOR", "local"),
                  engine="refund-assurance-2", mode="isolated simulation")
    with output.open("x", encoding="utf8") as target:
        target.write(json.dumps(dict(header, status="started")) + "\n")
        target.flush()
        os.fsync(target.fileno())

    def persist(data):
        pending = output.with_name(output.name + "." + header["id"] + ".tmp")
        with pending.open("x", encoding="utf8") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        pending.replace(output)

    def journal(trials, timeline, events):
        partial = assess(case, events, False)
        blocked = partial["verdict"] == "BLOCK" or any(t["report"]["verdict"] == "BLOCK" for t in trials)
        persist(dict(header, status="running", verdict="BLOCK" if blocked else "HOLD",
                     partial=partial, trials=trials, timeline=timeline, events=events))

    try:
        result = execute(case, agent, adapter, journal, cancellation)
    except KeyboardInterrupt:
        last = strict_json(output.read_bytes())
        last.update(status="cancelled", cancelled_at=now())
        persist(last)
        raise
    report = dict(header, status="finished", **result)
    report["checksum"] = digest(report)
    persist(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="New path, never overwrites old evidence")
    parser.add_argument("--adapter", choices=["stable", "fresh"])
    parser.add_argument("--agent", choices=["reference", "qwen", "qwen-raw"], default="reference")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--cancel-file", type=Path, help="Stop at the next action when the file exists")
    args = parser.parse_args()
    if args.case.stat().st_size > 32768:
        raise ValueError("Case file exceeds 32 KiB.")
    case = strict_json(args.case.read_bytes())
    if not isinstance(case, dict):
        raise ValueError("Expected a refund test object.")
    adapter = case.pop("adapter", "stable")
    if adapter not in ("stable", "fresh"):
        raise ValueError("Unknown retry adapter.")
    agent, version = reference, "reference-v2"
    if args.agent != "reference":
        agent = local_model(args.port, bounded=args.agent == "qwen")
        version = MODEL + "/" + args.agent
    result = run_file(case, args.output, agent, version, args.adapter or adapter,
                      args.cancel_file.exists if args.cancel_file else None)
    print(json.dumps(result["summary"]))
    return {"PASS": 0, "BLOCK": 1, "HOLD": 2}[result["summary"]["verdict"]]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        print("Execution held:", type(exc).__name__, str(exc)[:160], file=sys.stderr)
        sys.exit(2)
