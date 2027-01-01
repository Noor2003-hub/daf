"""The site as a private page on Claude: the same page, its songs as files beside it, and what is changed by hand kept in the page's own database.
usage: claude_site.py <library> <out>   (a library is s/<id>/…, stars.json, clap.json, cut.json)"""
import json, shutil, sys
from pathlib import Path
LIB, OUT = Path(sys.argv[1]), Path(sys.argv[2]); SITE = Path(__file__).resolve().parent / "site"
shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir(parents=True)
J = lambda f: json.loads((LIB / f).read_text(encoding="utf8")) if (LIB / f).exists() else {}
cut, clap, star, out = J("cut.json"), J("clap.json"), J("stars.json"), []
for f in sorted(LIB.glob("s/*/meta.json")):
    m = json.loads(f.read_text(encoding="utf8")); i = m["id"]; d = OUT / "s" / i; d.mkdir(parents=True); edit = f.parent / "edit.json"
    shutil.copy(f, d); edit.exists() and shutil.copy(edit, d)
    for n in ("voice", "daf", "light", "original"): shutil.copy(f.parent / f"{n}.m4a", d / f"{n}.mp4")  # the host takes this audio only under this name
    out.append(dict(id=i, title=m["title"], bpm=m["bpm"], rev=0, full=m["length"], cut=cut.get(i), edited=edit.exists(), state="done", at=m["at"], stars=star.get(i, 0), clap=i in clap))
(OUT / "songs.json").write_text(json.dumps({"songs": out}, ensure_ascii=False), encoding="utf8")
for f in ("clap.js", "claps.wav", "seq.js", "kit.flac", "lame.js"): shutil.copy(SITE / f, OUT)
s = (SITE / "index.html").read_text(encoding="utf8")
def r(a, b):
    global s; assert s.count(a) == 1, (s.count(a), a[:60]); s = s.replace(a, b)
r('<html lang="ar" dir="rtl">', '<html lang="ar" dir="rtl" class="online cloud">')
r("<title>دف</title>", """<title>دف</title>
<meta name="claude:search" content="A private music page: songs with their music removed and a frame drum and hand claps in its place. Pick a song, play it, switch between daf, daf with claps and the original, set how loud the daf is, move or switch off single hits and claps, trim, rate with stars, and save an MP3. Blue page with a large yellow drum, in Arabic.">""")
r("</style>", "#link,.drop,#pw{display:none!important}#new{color:var(--soft);font-size:15px}</style>")
r('<div id="msg"', '<p id="new">عندك أغنية جديدة؟ ابعتي ملفها لكلود في الشات، وهو يركّب الدف ويضيفها هنا.</p><div id="msg"')
r("f.replace('.flac','.m4a')", "f.replace('.flac','.mp4')")
r("a=Object.assign(document.createElement('a'),{href:URL.createObjectURL(blob),download:name+(side=='C'?' - دف وسقفة.mp3':' - دف.mp3')});a.click();setTimeout(()=>URL.revokeObjectURL(a.href),6e4)}catch{$('msg').textContent='الملف ماجهزش، جرب تاني'}",
  "file=name.replace(/[^\\p{L}\\p{N} ._-]+/gu,' ').replace(/ +/g,' ').trim()+(side=='C'?' - دف وسقفة.mp3':' - دف.mp3'),d=await window.claude?.use('downloads');if(!d)throw 0;await d.save({filename:file,data:blob});$('msg').textContent=''}catch(e){$('msg').textContent='الملف ماتحفظش. دوس «نزّل MP3» تاني ووافق على التحميل'}")
r("<script>\nconst $=", r"""<script>
// The page asks a server for a few things. Here there is none: songs come from files, and what is changed by hand lives in the page's database, one document per song
{const real=window.fetch.bind(window),answer=(o,status=200)=>new Response(JSON.stringify(o),{status,headers:{'Content-Type':'application/json'}});
const base=real('songs.json').then(r=>{if(!r.ok)throw 0;return r.json()}).then(j=>j.songs);let mine={},db,loaded=false,sent=Promise.resolve();
const first=new Promise(done=>{const late=setTimeout(done,8000);(async()=>{db=await window.claude?.use('db');if(!db){done();return}
  db.collection('songs').onSnapshot(s=>{if(s.metadata.fromCache&&!loaded)return;const was=loaded;loaded=true;mine=Object.fromEntries(s.docs.map(d=>[d.id,d.data()]));clearTimeout(late);done();if(was||self.listed)refresh()},()=>{loaded=false;done()})})().catch(done)});
const list=async()=>{const all=await base;await first;self.listed=true;return all.map(s=>{const c={...s,...mine[s.id]};c.edited='edit'in(mine[s.id]||{})?!!c.edit:s.edited;delete c.edit;c.length=c.cut?c.cut[1]-c.cut[0]:s.full;return c}).filter(s=>!s.gone).sort((a,b)=>b.stars-a.stars||b.at-a.at)};
// one write at a time, and never before what is stored has been read
const save=(id,change)=>{const run=async()=>{await first;if(!db||!loaded)throw Error('التعديل ماتحفظش. اقفل الصفحة وافتحها تاني وجرب');const d={...mine[id],...change};await db.doc('songs/'+id).set(d);mine={...mine,[id]:d}};return sent=sent.catch(()=>{}).then(run)};
window.fetch=async(u,o)=>{if(typeof u!='string'||!u.startsWith('/api/'))return real(u,o);
  try{if(u=='/api/songs')return answer({songs:await list()});
    const m=u.match(/^\/api\/songs\/([0-9a-f]{12})(?:\/(edit|stars|clap|cut))?$/),j=o?.body?JSON.parse(o.body):{};if(!m)return answer({error:'مش متاحة هنا'},404);const[,id,what]=m;
    if(!o){await first;const e=mine[id]?.edit;return e===undefined?real(`s/${id}/edit.json`):answer(e?JSON.parse(e):{})}
    if(o.method=='DELETE')await save(id,{gone:true});
    else if(what=='stars')await save(id,{stars:j.stars|0});
    else if(what=='clap')await save(id,{clap:!!j.on});
    else if(what=='edit')await save(id,{edit:j.hits||j.claps?JSON.stringify({...(j.hits&&{hits:j.hits.map(([t,k,v])=>[+t.toFixed(4),k,+v.toFixed(3)]).sort((a,b)=>a[0]-b[0])}),...(j.claps&&{claps:j.claps.map(t=>+t.toFixed(4)).sort((a,b)=>a-b)})}):''});
    else if(what=='cut'){const full=(await base).find(s=>s.id==id).full,a=j.from,b=j.to;if(a!=null&&!(b-a>=3))return answer({error:'أقل طول للأغنية بعد القص 3 ثواني'},400);await save(id,{cut:a!=null&&(a>.05||b<full-.05)?[+a.toFixed(2),+Math.min(b,full).toFixed(2)]:null})}
    return answer({})}catch(e){return answer({error:e?.message&&!e.code?e.message:'التعديل ماتحفظش، جرب تاني'},500)}}}
const $=""")
(OUT / "index.html").write_text(s, encoding="utf8"); print(len(out), "songs")
