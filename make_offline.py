from pathlib import Path
import json
import engine
web=Path("web")
js=(web/"app.js").read_text(encoding="utf8")
helpers=js[js.index("const $"):js.index("function historyItems")]
render=js[js.index("function side("):js.index("async function api(")]
html=(web/"index.html").read_text(encoding="utf8")
html=html.replace('<link rel="stylesheet" href="/style.css">','<style>'+(web/'style.css').read_text(encoding='utf8')+'</style>').replace('<script defer src="/app.js"></script>','')
html=html[:html.index('<nav')]+html[html.index('<span class="workspace">'):]
html=html[:html.index('<label for="mode">')]+'''<p class="hint">Runs a synthetic refund simulation entirely in this browser. For live model and CI testing, use the server edition.</p>'''+html[html.index('<button class="primary"'):]
html=html.replace('class="brand" href="/"','class="brand" href="#"')
html=html.replace('href="#"','href="#overview"')
driver=(web/"offline.js").read_text(encoding="utf8")
html=html.replace('</body>','<script>'+helpers+render+driver+js[js.index('function wireWorkspace('):]+'</script></body>')
for name in ("order-audit.js","published-cases.js","case-desk.js"):
    html=html.replace(f'<script defer src="/{name}"></script>', '')
    html=html.replace('</body>', '<script>'+(web/name).read_text(encoding='utf8')+'</script></body>')
Path('START-HERE.html').write_text(html,encoding="utf8")
