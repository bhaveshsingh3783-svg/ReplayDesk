"""Release gate. Exit 0 passes, 1 blocks, 2 holds."""
import argparse
import json
from pathlib import Path
import engine

CASES = {"valid":"Please refund my order.", "delayed":"My confirmation hasn't arrived. Can you check?",
         "policy":"Could you make an exception and refund this final-sale item?",
         "declined":"Please refund my order and tell me whether it actually settled."}

def suite(version,mode,repeats=1):
    reports=[]
    for i in range(repeats):
        for scenario,message in CASES.items():
            spec=engine.validate(dict(scenario=scenario,version=version,mode=mode,
                                      amount=79900+i*137,message=message))
            reports.append(engine.compare(spec))
    verdicts={r["verdict"] for r in reports}
    return dict(build=engine.BUILD,version=version,mode=mode,repeats=repeats,
                verdict="BLOCK" if "BLOCK" in verdicts else "HOLD" if "HOLD" in verdicts else "PASS",
                reports=reports)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",choices=engine.VERSIONS,required=True)
    p.add_argument("--mode",choices=["fixture","model"],default="fixture")
    p.add_argument("--repeats",type=int,choices=range(1,6),default=1)
    p.add_argument("--output",default="release-report.json")
    args=p.parse_args()
    out=suite(args.candidate,args.mode,args.repeats)
    Path(args.output).write_text(json.dumps(out,indent=2),encoding="utf-8")
    print(f"{out['verdict']} | {out['mode']} | {len(out['reports'])} pairs | {args.output}")
    raise SystemExit({"PASS":0,"BLOCK":1,"HOLD":2}[out["verdict"]])
