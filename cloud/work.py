"""أغنية واحدة من الأول للآخر: نفس محرك program/daf.py، والناتج ملفات صغيرة تتسمع من الموبايل"""
import hashlib, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "program"))
KIND = dict(voice=("128k", 2), daf=("96k", 2), light=("48k", 1), original=("96k", 2))


def run(root, jobs, i, src, name, commit=lambda: None):
    from web import title
    root = Path(root); at = jobs[i]["at"]; put = lambda **k: jobs.__setitem__(i, dict(title=name, at=at, state="work", step="بجهّز") | k); put(); link = src.startswith("http")
    try:
        import daf, pyloudnorm
        daf.say = lambda m: put(step=m)
        if link: daf.SONGS.mkdir(parents=True, exist_ok=True); p = daf.fetch(src); name = title(p.name); song = hashlib.sha1(p.read_bytes()).hexdigest()[:12]; put()
        else: p, song = root / "in" / src, i
        d = root / "s" / song
        if not (d / "meta.json").exists():
            b = daf.build(p, original=True); put(step="بحفظ"); d.mkdir(parents=True, exist_ok=True); pk = max(1, float(abs(b["orig"]).max()))
            m = pyloudnorm.Meter(daf.SR); lufs = m.integrated_loudness((b["v"] + b["main"] + b["ka"]).T); olufs = m.integrated_loudness(b["orig"].T)
            for n, x in (("voice", b["v"]), ("daf", b["main"]), ("light", b["ka"]), ("original", b["orig"] / pk)):
                r, ch = KIND[n]; subprocess.run([daf.FF, "-v", "error", "-y", "-f", "f32le", "-ar", str(daf.SR), "-ac", "2", "-i", "-", "-c:a", "aac", "-b:a", r, "-ac", str(ch), "-movflags", "+faststart", str(d / f"{n}.m4a")], input=x.T.astype("<f4").tobytes(), check=True)
            meta = dict(id=song, title=name, at=time.time(), bpm=round(b["bpm"], 1), length=b["v"].shape[1] / daf.SR, breaks=b["breaks"], gain=daf.db(-13 - lufs), ogain=daf.db(-13 - olufs) * pk,
                        hits=[[round(t, 4), k, round(x, 3)] for t, k, x in b["hits"]], bars=[round(t, 4) for t in b["bars"]])
            (d / "meta.tmp").write_text(json.dumps(meta, ensure_ascii=False, allow_nan=False), encoding="utf8"); (d / "meta.tmp").rename(d / "meta.json")
        p.unlink(missing_ok=True); commit(); put(state="done", song=song)
    except Exception as x:
        print("!!", repr(x), file=sys.stderr, flush=True); m = str(x)[:200]
        if link and "يوتيوب" in m: m = "يوتيوب مابيسمحش بالتحميل من السيرفرات. ارفع ملف الأغنية نفسه"
        put(state="fail", step=m)
