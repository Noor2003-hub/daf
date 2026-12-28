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


class Cancelled(Exception): pass


def reporter(jobs, i, name):
    """put(...) tells the page how far this is, and stops the work if the person cancelled it or started it again"""
    at = (jobs.get(i) or {}).get("at")
    def put(**k):
        if at is None or (jobs.get(i) or {}).get("at") != at: raise Cancelled
        jobs[i] = dict(title=name, at=at, state="work", step="بجهّز") | k
    return put


def record(root, i, **k):
    f = Path(root) / "r" / f"{i}.json"; r = json.loads(f.read_text(encoding="utf8")) | k
    if k: t = f.with_suffix(".tmp"); t.write_text(json.dumps(r, ensure_ascii=False), encoding="utf8"); t.rename(f)
    return r


def audio(root, i, commit):
    """the song's file, fetched from its link the first time it is needed"""
    import daf
    r = record(root, i)
    if not r.get("src"):
        daf.SONGS.mkdir(parents=True, exist_ok=True); f = daf.fetch(r["url"]); src = f"{i}{f.suffix.lower()}"; shutil.move(f, root / "in" / src); record(root, i, src=src); commit()
        return root / "in" / src
    return root / "in" / r["src"]


def listen(root, jobs, i, name, commit=lambda: None, hear=words):
    """the fallback when nobody has written the words down: hear them"""
    root = Path(root); put = reporter(jobs, i, name)
    try:
        put()
        import daf
        daf.say = lambda m: put(step=m)
        lines, length = hear(audio(root, i, commit), daf.say); put(step="بحفظ"); record(root, i, lines=lines, length=length, by="heard", credit=""); commit(); put(state="done", song=i)
    except Cancelled: return
    except Exception as x: broke(x, put)


def broke(x, put):
    print("!!", repr(x), file=sys.stderr, flush=True); m = str(x)[:200]
    if "يوتيوب" in m: m = "يوتيوب رفض التحميل من السيرفر. افتح الأغنية من القايمة وارفع ملفها"
    try: put(state="fail", step=m)
    except Cancelled: pass


def run(root, jobs, i, name, commit=lambda: None):
    root = Path(root); put = reporter(jobs, i, name)
    try:
        put()
        import daf, pyloudnorm
        daf.say = lambda m: put(step=m)
        p, song = audio(root, i, commit), i
        d = root / "s" / song
        if not (d / "meta.json").exists():
            b = daf.build(p, original=True); put(step="بحفظ"); d.mkdir(parents=True, exist_ok=True); pk = max(1, float(abs(b["orig"]).max()))
            m = pyloudnorm.Meter(daf.SR); lufs = m.integrated_loudness((b["v"] + b["main"] + b["ka"]).T); olufs = m.integrated_loudness(b["orig"].T)
            for n, x in (("voice", b["v"]), ("daf", b["main"]), ("light", b["ka"]), ("original", b["orig"] / pk)):
                r, ch = KIND[n]; subprocess.run([daf.FF, "-v", "error", "-y", "-f", "f32le", "-ar", str(daf.SR), "-ac", "2", "-i", "-", "-c:a", "aac", "-b:a", r, "-ac", str(ch), "-movflags", "+faststart", str(d / f"{n}.m4a")], input=x.T.astype("<f4").tobytes(), check=True)
            meta = dict(id=song, title=name, at=time.time(), bpm=round(b["bpm"], 1), length=b["v"].shape[1] / daf.SR, breaks=b["breaks"], gain=daf.db(-13 - lufs), ogain=daf.db(-13 - olufs) * pk,
                        hits=[[round(t, 4), k, round(x, 3)] for t, k, x in b["hits"]], bars=[round(t, 4) for t in b["bars"]])
            put(step="بحفظ")
            (d / "meta.tmp").write_text(json.dumps(meta, ensure_ascii=False, allow_nan=False), encoding="utf8"); (d / "meta.tmp").rename(d / "meta.json")
        for f in (p, root / "r" / f"{song}.json"): f.unlink(missing_ok=True)
        commit(); put(state="done", song=song, made=True)
    except Cancelled: return
    except Exception as x: broke(x, put)
