"""python web/build.py <library>   →   web/site, everything the page needs (a library is s/<id>/…, stars.json, clap.json, cut.json)"""
import json, shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; LIB, OUT, SITE = Path(sys.argv[1]), HERE / "site", HERE.parent / "program" / "site"
shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
J = lambda f: json.loads((LIB / f).read_text(encoding="utf8")) if (LIB / f).exists() else {}
cut, clap, star, out = J("cut.json"), J("clap.json"), J("stars.json"), []
for f in sorted(LIB.glob("s/*/meta.json")):
    m = json.loads(f.read_text(encoding="utf8")); i = m["id"]; shutil.copytree(f.parent, OUT / "s" / i)
    out.append(dict(id=i, title=m["title"], bpm=m["bpm"], rev=m.get("rev", 0), full=m["length"], cut=cut.get(i), edited=(f.parent / "edit.json").exists(), state="done", at=m["at"], stars=star.get(i, 0), clap=i in clap))
(OUT / "songs.json").write_text(json.dumps({"songs": out}, ensure_ascii=False), encoding="utf8")
for f in ("clap.js", "claps.wav", "seq.js", "kit.flac", "lame.js"): shutil.copy(SITE / f, OUT)
s = (SITE / "index.html").read_text(encoding="utf8")
def r(a, b):
    global s; assert s.count(a) == 1, (s.count(a), a[:60]); s = s.replace(a, b)
r('<html lang="ar" dir="rtl">', '<html lang="ar" dir="rtl" class="online cloud">')
r("</style>", "#link,.drop,.guest :is(#pw,#share,#cut,#hitsb,#erase){display:none!important}.guest #stars{pointer-events:none}#share{border:1px solid var(--line);border-radius:12px;padding:10px 16px}@media(max-width:860px){#share{order:3}}</style>")
r('<a href="/password" id="pw">', '<button id="share">انسخ لينك للمشاركة</button><a href="/password" id="pw">')
r("</script></body>", """// whoever opens this link can listen, and change nothing
$('share').onclick=async()=>{const b=$('share');try{const{link}=await api('/api/share');try{await navigator.clipboard.writeText(link);b.textContent='اتنسخ. اللي معاه اللينك يسمع بس';setTimeout(()=>b.textContent='انسخ لينك للمشاركة',4000)}catch{$('msg').textContent=link}}catch(e){$('msg').textContent=e.message}};
</script></body>""")
(OUT / "index.html").write_text(s, encoding="utf8"); print(len(out), "songs")
