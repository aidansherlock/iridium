"""Write the public web demo's files from this checkout's desk: the desk's own files with site-relative addresses.

    python -I -B docs/qa/webdemo/build_demo.py OUT_DIR OLD_DEMO_DIR

Writes OUT_DIR/static (the desk's files) and OUT_DIR/demo/index.html, copies demo.js from beside this script (the shim is kept
here, where the suite checks it) and demo.css from OLD_DEMO_DIR (the demo folder of the site as published) unchanged. The recorded answers are a separate step: record_demo.py.
Fails if an address that only the local server answers is left in what it wrote.
"""
import re, shutil, sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "iridium" / "dashboard" / "static"
OUT, OLD = Path(sys.argv[1]), Path(sys.argv[2])
# pages and pictures the site has its own versions of, or never shows
SKIP = shutil.ignore_patterns("index.html", "landing.html", "overview.html", "sign-in.html", "overview-sample*.png", "landing.js", "landing.css")
BANNER = '<div class="irdemo" role="region" aria-label="About this demo"><span class="dot" aria-hidden="true"></span><span><b>Live demo</b><span class="long"> · synthetic data, nothing is saved</span></span><a href="../#beta">Get a beta invite</a></div>\n'


def once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


static = OUT / "static"
if static.exists():
    shutil.rmtree(static)
shutil.copytree(SRC, static, ignore=SKIP)
for f in static.rglob("*"):
    if f.suffix not in (".js", ".css") or "vendor" in f.parts:
        continue
    s = t = f.read_text(encoding="utf-8")
    if f.suffix == ".css":
        t = t.replace("url(/static/", "url(../")                          # a stylesheet's addresses are read from its own folder
    else:
        t = t.replace('"/static/', '"../static/')                         # a script's addresses are read from the demo page
        t = re.sub(r'href="/(privacy|terms|risk|security)"', r'href="../\1/"', t)
        t = re.sub(r'href="/api/public-record\.csv[^"]*"', 'href="data/record.csv"', t)
    if t != s:
        f.write_bytes(t.encode("utf-8"))
    left = re.findall(r'''["'`(]/(?:static|landing|desk|overview|sign-in|privacy|terms|risk|security)\b[^"'`)]*''', t)
    assert not left, (f, left)

page = (SRC / "index.html").read_text(encoding="utf-8")
page = page.replace('"/static/', '"../static/')
page = once(page, "<title>Iridium</title>", '<title>Iridium Live Demo</title>\n<meta name="description" content="The Iridium desk running in your browser on a recorded demo scan. Synthetic data, nothing is saved, no install.">')
page = once(page, 'href="/landing"', 'href="../"')
page = once(page, "</head>", '<link rel="stylesheet" href="demo.css">\n<script src="demo.js"></script>\n</head>')
page = once(page, '<script type="module"', BANNER + '<script type="module"')
assert not re.findall(r'(?:href|src)="/', page)
demo = OUT / "demo"
(demo / "data").mkdir(parents=True, exist_ok=True)
(demo / "index.html").write_bytes(page.encode("utf-8"))
shutil.copyfile(Path(__file__).with_name("demo.js"), demo / "demo.js")       # record_demo.py then writes its CLOCK line
if (OLD / "demo.css").resolve() != (demo / "demo.css").resolve():
    shutil.copyfile(OLD / "demo.css", demo / "demo.css")
print("wrote", static, "and", demo)
