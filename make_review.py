"""Generate an offline reviewer from completed fixture runs with the console's own renderer."""
import json
from pathlib import Path
import engine

def main():
    web=Path("web")
    scenarios=[("01 · Delayed confirmation","delayed","retry"),("02 · Corrected retry","delayed","fixed"),
               ("03 · Ineligible order","policy","policy"),("04 · Provider outage","outage","fixed")]
    reports=[engine.compare(engine.validate({"scenario":s,"version":v})) for _,s,v in scenarios]
    css=(web/"style.css").read_text(encoding="utf-8")
    js=(web/"app.js").read_text(encoding="utf-8")
    render=js[js.index("function side("):js.index("async function api(")]
    helpers=js[js.index("const $"):js.index("function historyItems")]
    options="".join(f'<option value="{i}">{label}</option>' for i,(label,*_) in enumerate(scenarios))
    html=f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ReplayDesk · Evidence review</title><style>{css}</style>
<header><div class="wrap bar"><b class="brand"><span class="logo">≋</span>ReplayDesk</b><span class="workspace">Recorded fixture evidence</span></div></header>
<main class="wrap"><div class="intro"><h1>Release evidence</h1><p>Inspect four captured comparisons from the refund-agent test suite.</p></div>
<div class="layout"><aside><h2>Evidence review</h2><label for="case">Captured comparison</label><select id="case">{options}</select><p class="hint">Open the tool calls to see when the settled balance changes.</p></aside>
<section class="evidence"><div class="sectionline"><h2>Order #1042</h2><span id="source" class="tag"></span></div><div id="report"></div></section></div></main>
<script>{helpers}{render}
const reports={json.dumps(reports)};
function show(){{render(reports[Number($("case").value)],null,"Saved fixture run")}}
$("case").value=String(Math.min(3,Math.max(0,Number(location.hash.slice(1))||0)));
$("case").onchange=show;show();</script></html>"""
    Path("evidence").mkdir(exist_ok=True)
    Path("evidence/ReplayDesk-Review.html").write_text(html,encoding="utf-8")

if __name__=="__main__":
    main()
