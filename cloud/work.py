"""أغنية واحدة من الأول للآخر: نفس محرك program/daf.py، والناتج ملفات صغيرة تتسمع من الموبايل"""
import hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "program"))
KIND = dict(voice=("128k", 2), daf=("96k", 2), light=("48k", 1), original=("96k", 2))


def words(path, say):
    """what is sung, line by line. The model hears the whole mix: separating the voice first costs as much as making the song"""
    import daf, numpy as np
    from faster_whisper import WhisperModel
    raw = subprocess.run([daf.FF, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout; path = np.frombuffer(raw, np.float32)
    say("بسمع الكلمات"); m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=8)
    opts = dict(beam_size=5, condition_on_previous_text=False, no_repeat_ngram_size=0, initial_prompt="كلمات أغنية بالعامية المصرية:", vad_filter=False)
    _, info = m.transcribe(path, language_detection_segments=4, vad_filter=False); lang = info.language if info.language_probability > .7 else "ar"
    if lang != "ar": opts["initial_prompt"] = None
    segs, info = m.transcribe(path, language=lang, **opts); out = []
    for s in segs:
        t = s.text.strip()
        if not t or any(x in t for x in GHOSTS): continue
        out.append([round(s.start, 2), round(s.end, 2), t]); say(f"بسمع الكلمات {min(99, int(s.end / info.duration * 100))}%")
    return out, info.duration


# lines the model invents over music, learned from subtitles
GHOSTS = ("نانسي قنقر", "اشتركوا في القناة", "اشترك في القناة", "ترجمة", "كلمات أغنية بالعامية المصرية", "Amara.org", "Thanks for watching")


def listen(root, jobs, i, src, name, commit=lambda: None, hear=words):
    """the first half: get the file, write down the words, and wait for a decision"""
    from web import title
    root = Path(root); at = jobs[i]["at"]; put = lambda **k: jobs.__setitem__(i, dict(title=name, at=at, state="work", step="بجهّز") | k); put(); link = src.startswith("http")
    try:
        import daf
        daf.say = lambda m: put(step=m)
        if link:
            daf.SONGS.mkdir(parents=True, exist_ok=True); f = daf.fetch(src); name = title(f.name); song = hashlib.sha1(f.read_bytes()).hexdigest()[:12]; put()
            src = f"{song}{f.suffix.lower()}"
            if (root / "s" / song / "meta.json").exists(): f.unlink(); put(state="done", song=song); return
            shutil.move(f, root / "in" / src)
        else: song = i
        p, d = root / "in" / src, root / "r"; d.mkdir(exist_ok=True)
        x = subprocess.run([daf.FF, "-v", "error", "-y", "-i", str(p), "-vn", "-ac", "1", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(d / f"{song}.m4a")], capture_output=True, text=True)
        if x.returncode: raise RuntimeError("الملف مش مقروء")
        lines, length = hear(d / f"{song}.m4a", daf.say)
        (d / "tmp").write_text(json.dumps(dict(id=song, title=name, src=src, at=time.time(), length=length, lines=lines), ensure_ascii=False), encoding="utf8"); (d / "tmp").rename(d / f"{song}.json")
        commit(); put(state="done", song=song)
    except Exception as x: broke(x, link, put)


def broke(x, link, put):
    print("!!", repr(x), file=sys.stderr, flush=True); m = str(x)[:200]
    if link and "يوتيوب" in m: m = "يوتيوب مابيسمحش بالتحميل من السيرفرات. ارفع ملف الأغنية نفسه"
    put(state="fail", step=m)


def run(root, jobs, i, src, name, commit=lambda: None):
    root = Path(root); at = jobs[i]["at"]; put = lambda **k: jobs.__setitem__(i, dict(title=name, at=at, state="work", step="بجهّز") | k); put()
    try:
        import daf, pyloudnorm
        daf.say = lambda m: put(step=m)
        p, song = root / "in" / src, i
        d = root / "s" / song
        if not (d / "meta.json").exists():
            b = daf.build(p, original=True); put(step="بحفظ"); d.mkdir(parents=True, exist_ok=True); pk = max(1, float(abs(b["orig"]).max()))
            m = pyloudnorm.Meter(daf.SR); lufs = m.integrated_loudness((b["v"] + b["main"] + b["ka"]).T); olufs = m.integrated_loudness(b["orig"].T)
            for n, x in (("voice", b["v"]), ("daf", b["main"]), ("light", b["ka"]), ("original", b["orig"] / pk)):
                r, ch = KIND[n]; subprocess.run([daf.FF, "-v", "error", "-y", "-f", "f32le", "-ar", str(daf.SR), "-ac", "2", "-i", "-", "-c:a", "aac", "-b:a", r, "-ac", str(ch), "-movflags", "+faststart", str(d / f"{n}.m4a")], input=x.T.astype("<f4").tobytes(), check=True)
            meta = dict(id=song, title=name, at=time.time(), bpm=round(b["bpm"], 1), length=b["v"].shape[1] / daf.SR, breaks=b["breaks"], gain=daf.db(-13 - lufs), ogain=daf.db(-13 - olufs) * pk,
                        hits=[[round(t, 4), k, round(x, 3)] for t, k, x in b["hits"]], bars=[round(t, 4) for t in b["bars"]])
            (d / "meta.tmp").write_text(json.dumps(meta, ensure_ascii=False, allow_nan=False), encoding="utf8"); (d / "meta.tmp").rename(d / "meta.json")
        for f in (p, root / "r" / f"{song}.json", root / "r" / f"{song}.m4a"): f.unlink(missing_ok=True)
        commit(); put(state="done", song=song)
    except Exception as x: broke(x, False, put)
