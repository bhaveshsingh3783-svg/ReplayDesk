"""Review your refund JSON locally, in CI, or submit it to your team installation."""
import argparse
import json
import os
from pathlib import Path
from refund_review import analyze, normalize, replay
from assurance import strict_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--server", help="ReplayDesk base URL, including any managed proxy prefix")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sandbox", action="store_true")
    args = parser.parse_args()
    if args.input.stat().st_size > 1048576:
        raise ValueError("Use an export up to 1 MB.")
    data = normalize(strict_json(args.input.read_bytes()))
    result = dict(project=data["project"], run_id=data["run_id"], report=analyze(data))
    if args.server:
        from replaydesk_client import ReplayDesk
        result = ReplayDesk(args.server, os.getenv("REPLAY_WORKSPACE_TOKEN", "")).submit(data)
    if args.sandbox:
        result["sandbox"] = replay(data)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(result["report"]["verdict"], len(result["report"]["findings"]), "findings")
    return {"PASS": 0, "BLOCK": 1, "HOLD": 2}[result["report"]["verdict"]]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as error:
        print("Review unavailable:", error)
        raise SystemExit(2)
