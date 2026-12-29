"""موقع «دف» على السيرفر: دخول بكلمة سر، رفع، ومكتبة محفوظة. المعالجة نفسها في modal_app.py"""
import hashlib, hmac, json, os, re, secrets, shutil, threading, time, unicodedata, urllib.parse
from pathlib import Path
import flags, lyrics
from bottle import Bottle, HTTPResponse, redirect, request, response, static_file

AUDIO = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".mov", ".webm", ".mkv"}
LIMIT, STALE, DAYS = 200 << 20, 3 * 3600, 180  # one song at a time, so a queue can wait
ID = "<i:re:[0-9a-f]{12}>"
NOTES = json.loads((Path(__file__).parent / "notes.json").read_text(encoding="utf8"))  # Claude's reading of the songs in the owner's playlist, by video


def title(name):
    s = unicodedata.normalize("NFC", Path(name).stem); s = re.sub(r"^YTSave\.\w+_YouTube_Media_.{11}_", "", s); s = re.sub(r"_\d{3}_\d+k$", "", s)
    ar = " ".join(re.findall(r"[\u0600-\u06ff]+", s)); s = ar if len(ar) > 3 else re.sub(r"[-_]+", " ", s)
    return re.sub(r'[/\\:*?"<>|\x00-\x1f]', " ", s).strip(" .")[:80] or "أغنية"


def make(root, site, jobs, start, commit=lambda: None, reload=lambda: None, secure=True):
    """root: the lasting disk. jobs: a dict that the worker can also write. start(step, id, title): hand a song to the worker, to listen or to make"""
    root, site, app = Path(root), Path(site), Bottle(); songs_dir, inbox, review, auth, rated = root / "s", root / "in", root / "r", root / "auth.json", root / "stars.json"
    for d in (songs_dir, inbox, review): d.mkdir(parents=True, exist_ok=True)
    tries = []; app.catchall = True; writing = threading.Lock()

    def fail(m, code=400): return HTTPResponse(json.dumps({"error": m}, ensure_ascii=False), code, {"Content-Type": "application/json"})
    def creds():
        if not auth.exists(): reload()
        return json.loads(auth.read_text()) if auth.exists() else None
    scrypt = lambda pw, salt: hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()
    sign = lambda c, exp: hmac.new(bytes.fromhex(c["key"]), str(exp).encode(), "sha256").hexdigest()
    def inside():
        c = creds(); exp, _, sig = (request.get_cookie("daf") or "").partition(".")
        return bool(c and exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(sig, sign(c, int(exp))))
    def let_in(c):
        exp = int(time.time()) + DAYS * 86400
        response.set_cookie("daf", f"{exp}.{sign(c, exp)}", max_age=DAYS * 86400, path="/", httponly=True, secure=secure, samesite="lax")

    @app.hook("before_request")
    def guard():
        # a page on another site cannot add this header without permission it never gets
        if request.method not in ("GET", "HEAD") and request.headers.get("X-Daf") != "1": raise fail("طلب مرفوض", 403)
        if request.path == "/login" or inside(): return
        if request.path == "/": redirect("/login", 303)
        raise fail("ادخل بكلمة السر الأول", 401)

    @app.hook("after_request")
    def headers():
        for k, v in {"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"}.items(): response.headers[k] = v

    page = lambda mode: (Path(__file__).parent / "login.html").read_text(encoding="utf8").replace("__MODE__", mode)

    @app.get("/login")
    def login_page():
        response.content_type = "text/html; charset=utf-8"; response.headers["Cache-Control"] = "no-store"
        reload(); return page("enter" if creds() else "create")  # reload: the owner may have just reset it

    @app.get("/password")
    def password_page():
        response.content_type = "text/html; charset=utf-8"; response.headers["Cache-Control"] = "no-store"; return page("change")

    def fresh(pw):  # a new key too, so every other device has to sign in again
        salt = secrets.token_hex(16); c = dict(salt=salt, hash=scrypt(pw, salt), key=secrets.token_hex(32)); auth.write_text(json.dumps(c)); commit(); return c

    def check(c, pw):
        now = time.time(); tries[:] = [t for t in tries if t > now - 600]
        if len(tries) >= 10: return fail("محاولات كتير غلط. استنى 10 دقايق", 429)
        if not hmac.compare_digest(scrypt(pw, c["salt"]), c["hash"]): tries.append(now); return fail("كلمة السر غلط", 403)

    @app.post("/password")
    def change():
        j = request.json or {}; new = str(j.get("password", "")); bad = check(creds(), str(j.get("old", "")))
        if bad: return bad
        if len(new) < 8: return fail("اختار كلمة سر من 8 حروف على الأقل")
        let_in(fresh(new)); return {}

    @app.post("/login")
    def login():
        pw = str((request.json or {}).get("password", "")); c = creds()
        if c is None:
            if len(pw) < 8: return fail("اختار كلمة سر من 8 حروف على الأقل")
            c = fresh(pw)
        elif bad := check(c, pw): return bad
        let_in(c); return {}

    @app.get("/")
    def home():
        html = (site / "index.html").read_text(encoding="utf8"); a = '<html lang="ar" dir="rtl">'; assert html.count(a) == 1
        response.content_type = "text/html; charset=utf-8"; response.headers["Cache-Control"] = "no-cache"; return html.replace(a, a[:-1] + ' class="online cloud">')

    @app.get("/<f:re:lame.js|clap.js|claps.wav|seq.js|kit.flac>")
    def asset(f): r = static_file(f, str(site)); r.set_header("Cache-Control", "no-cache"); return r

    @app.get("/api/songs")
    def songs():
        response.headers["Cache-Control"] = "no-store"; now = time.time(); waiting = {k: j for k, j in dict(jobs.items()).items()}
        # the disk seen here can be older than the worker's: a job leaves only once its own result is in sight
        there = lambda j: (songs_dir / j["song"] / "meta.json").exists() if j.get("made") else (review / f"{j['song']}.json").exists()
        if any(j["state"] == "done" for j in waiting.values()): reload()
        out = []; score = stars(); hands = claps(); trims = cuts()
        for f in songs_dir.glob("*/meta.json"): m = json.loads(f.read_text(encoding="utf8")); out.append(dict(id=m["id"], title=m["title"], bpm=m["bpm"], rev=m.get("rev", 0), length=m["length"] if m["id"] not in trims else trims[m["id"]][1] - trims[m["id"]][0], cut=trims.get(m["id"]), edited=(f.parent / "edit.json").exists(), state="done", at=m["at"], stars=score.get(m["id"], 0), clap=m["id"] in hands))
        have = {s["id"] for s in out}; show = []; busy = {k for k, j in waiting.items() if j["state"] in ("wait", "work") or j.get("made")}
        for f in review.glob("*.json"):
            r = json.loads(f.read_text(encoding="utf8"))
            if r["id"] not in have: have.add(r["id"]); r["id"] in busy or show.append(dict(id=r["id"], title=r["title"], at=r["at"], state="review", v=(note(r) or {}).get("v", ""), words=len(r["lines"])))
        for k, j in waiting.items():
            if j["state"] == "done":
                if there(j): jobs.pop(k, None)
                else: show.append(j | dict(id=k, state="work", step="بحفظ"))
            elif j["state"] != "fail" and now - j["at"] > STALE: j = j | dict(state="fail", step="الأغنية وقفت في النص. جرب تاني"); jobs[k] = j; show.append(j | dict(id=k))
            else: show.append(j | dict(id=k))
        return {"songs": sorted((j for j in show if j["state"] != "review"), key=lambda j: -j["at"]) + sorted(out, key=lambda s: (-s["stars"], -s["at"])) + sorted((j for j in show if j["state"] == "review"), key=lambda j: -j["at"])}

    def queue(i, t, step):
        j = jobs.get(i)
        if j and j["state"] in ("wait", "work") and time.time() - j["at"] < STALE: return {"id": i}
        jobs[i] = dict(title=t, state="wait", step="مستنية دورها", at=time.time()); start(step, i, t); return {"id": i}

    def save(r):
        f = review / f"{r['id']}.json"; t = f.with_suffix(".tmp"); t.write_text(json.dumps(r, ensure_ascii=False), encoding="utf8"); t.rename(f); commit()

    def written(x): return dict(lines=lyrics.lines(x), by="lrclib", credit=f"{x['artistName']} - {x['trackName']}", length=x.get("duration") or 0)

    def new(i, t, channel="", url="", src=""):
        """look for the words in writing. Nothing is heard and nothing is made until the person asks"""
        r = dict(id=i, title=t, channel=channel, url=url, src=src, at=time.time(), length=0, lines=[], by="", credit=""); own = lyrics.described(url) if url else None
        if own: r |= dict(lines=lyrics.plain(own), by="youtube")
        elif got := lyrics.find(t, channel): r |= written(got[0])
        save(r); return {"id": i, "review": True}

    def body():
        name = urllib.parse.unquote(request.query_string.partition("name=")[2]); ext = Path(name).suffix.lower()
        if ext not in AUDIO: raise fail("النوع ده مش مدعوم. ارفع ملف صوت أو فيديو زي MP3 أو M4A")
        if not 0 < request.content_length <= LIMIT: raise fail("الملف فاضي أو أكبر من 200 ميجا", 413)
        tmp = Path("/tmp") / f"up-{secrets.token_hex(8)}"; h = hashlib.sha1()
        with open(tmp, "wb") as f:
            body = request.body  # reading request.body again would start over
            while b := body.read(1 << 20): f.write(b); h.update(b)
        return tmp, h.hexdigest()[:12], ext, name

    @app.post("/api/songs")
    def upload():
        if (request.content_type or "").startswith("application/json"):
            u = str((request.json or {}).get("url", "")).strip(); h = urllib.parse.urlparse(u)
            if h.scheme not in ("http", "https") or not h.netloc: return fail("اللينك ده مش مظبوط")
            v = lyrics.VID.search(u)
            if not v and "list=" in u: return fail("ده لينك بلاي ليست. الصق لينكات الأغاني نفسها، وممكن كلهم مرة واحدة")
            if v: u = f"https://www.youtube.com/watch?v={v[1]}"
            i = hashlib.sha1(u.encode()).hexdigest()[:12]
            if (songs_dir / i / "meta.json").exists(): return {"id": i, "have": True}
            if (review / f"{i}.json").exists(): return {"id": i, "review": True}
            t, ch = lyrics.video(u) or ("", "")
            if v and not t: return fail("الفيديو ده خاص أو ممسوح")
            return new(i, t or title(h.path), ch, u)
        tmp, i, ext, name = body()
        if (songs_dir / i / "meta.json").exists(): tmp.unlink(); return {"id": i, "have": True}
        if (review / f"{i}.json").exists(): tmp.unlink(); return {"id": i, "review": True}
        dst = inbox / f"{i}{ext}"; shutil.move(tmp, dst); return new(i, re.sub(r"[_]+", " ", Path(name).stem)[:160], src=dst.name)

    @app.delete(f"/api/jobs/{ID}")
    def dismiss(i):
        j = jobs.get(i); jobs.pop(i, None)
        if j and j["state"] in ("wait", "work") and (review / f"{i}.json").exists():  # cancelled: back to the words, without the file
            r = pending(i)
            if r.get("src") and r.get("url"): (inbox / r["src"]).unlink(missing_ok=True); r["src"] = ""; save(r)
        return {}

    def pending(i):
        f = review / f"{i}.json"
        if not f.exists(): reload()
        if not f.exists(): raise fail("الأغنية دي مش في المراجعة", 404)
        return json.loads(f.read_text(encoding="utf8"))

    stars = lambda: json.loads(rated.read_text()) if rated.exists() else {}

    @app.post(f"/api/songs/{ID}/stars")
    def rate(i):
        n = (request.json or {}).get("stars")
        if type(n) is not int or not 0 <= n <= 5: return fail("التقييم من 1 لـ 5")
        if not (songs_dir / i / "meta.json").exists(): return fail("الأغنية دي مش في المكتبة", 404)
        with writing:
            s = stars(); s.pop(i, None)
            if n: s[i] = n
            t = rated.with_suffix(".tmp"); t.write_text(json.dumps(s)); t.rename(rated); commit()
        return {}

    clapped = root / "clap.json"; claps = lambda: json.loads(clapped.read_text()) if clapped.exists() else {}

    @app.post(f"/api/songs/{ID}/clap")
    def clap(i):
        on = (request.json or {}).get("on") is True
        if not (songs_dir / i / "meta.json").exists(): return fail("الأغنية دي مش في المكتبة", 404)
        with writing:
            c = claps(); c.pop(i, None)
            if on: c[i] = True
            t = clapped.with_suffix(".tmp"); t.write_text(json.dumps(c)); t.rename(clapped); commit()
        return {}

    trimmed = root / "cut.json"; cuts = lambda: json.loads(trimmed.read_text()) if trimmed.exists() else {}

    @app.post(f"/api/songs/{ID}/cut")
    def cut(i):
        """only the two times are kept: the song itself is never shortened"""
        j, f = request.json or {}, songs_dir / i / "meta.json"
        if not f.exists(): return fail("الأغنية دي مش في المكتبة", 404)
        full = json.loads(f.read_text(encoding="utf8"))["length"]; a, b = j.get("from"), j.get("to"); whole = a is None and b is None
        if not whole:
            if not all(type(x) in (int, float) and 0 <= x <= full + .1 for x in (a, b)) or b - a < 3: return fail("أقل طول للأغنية بعد القص 3 ثواني")
        with writing:
            c = cuts(); c.pop(i, None)
            if not whole and (a > .05 or b < full - .05): c[i] = [round(a, 2), round(min(b, full), 2)]
            t = trimmed.with_suffix(".tmp"); t.write_text(json.dumps(c)); t.rename(trimmed); commit()
        return {}

    @app.get(f"/api/songs/{ID}/edit")
    def edited(i):
        f = songs_dir / i / "edit.json"; response.headers["Cache-Control"] = "no-store"; return json.loads(f.read_text()) if f.exists() else {}

    @app.post(f"/api/songs/{ID}/edit")
    def edit(i):
        """hits placed by hand. The song's own list in meta.json is never touched"""
        j, d = request.json or {}, songs_dir / i
        if not (d / "meta.json").exists(): return fail("الأغنية دي مش في المكتبة", 404)
        full = json.loads((d / "meta.json").read_text(encoding="utf8"))["length"]; num = lambda x: type(x) in (int, float); out = {}
        h, c = j.get("hits"), j.get("claps")
        if h is not None:
            if not (type(h) is list and len(h) <= 6000 and all(type(x) is list and len(x) == 3 and all(map(num, x)) and 0 <= x[0] <= full and x[1] in (0, 1, 2) and 0 < x[2] <= 3 for x in h)): return fail("التعديل مش مظبوط")
            out["hits"] = sorted([round(t, 4), int(k), round(v, 3)] for t, k, v in h)
        if c is not None:
            if not (type(c) is list and len(c) <= 4000 and all(num(t) and 0 <= t <= full for t in c)): return fail("التعديل مش مظبوط")
            out["claps"] = sorted(round(t, 4) for t in c)
        with writing:
            if out: t = d / "edit.tmp"; t.write_text(json.dumps(out)); t.rename(d / "edit.json")
            else: (d / "edit.json").unlink(missing_ok=True)
            commit()
        return {}

    def note(r):
        v = lyrics.VID.search(r.get("url") or ""); return NOTES.get(v[1]) if v else None

    @app.get(f"/api/review/{ID}")
    def words(i):
        r = pending(i); response.headers["Cache-Control"] = "no-store"
        return {k: r.get(k) for k in ("id", "title", "length", "url", "by", "credit")} | dict(audio=bool(r.get("src")), note=note(r), why=flags.WHY, lines=[dict(t=a, e=b, x=x, m=flags.mark(x)) for a, b, x in r["lines"]])

    @app.get(f"/r/{ID}")
    def hear(i):
        r = pending(i); return static_file(r["src"], str(inbox)) if r.get("src") else fail("مفيش ملف", 404)

    @app.post(f"/api/review/{ID}/search")
    def other(i):
        r, q = pending(i), str((request.json or {}).get("q", "")).strip()[:200]; got = {x["id"]: x for x in (lyrics.search(q) if q else []) + lyrics.find(q or r["title"], "" if q else r.get("channel", ""))}
        return {"found": [dict(n=n, name=f"{x['artistName']} - {x['trackName']}", length=x.get("duration") or 0, lines=len(lyrics.lines(x))) for n, x in list(got.items())[:12]]}

    @app.post(f"/api/review/{ID}/words")
    def choose(i):
        r, j = pending(i), request.json or {}
        if j.get("n"):
            x = lyrics.one(j["n"])
            if not x: return fail("الكلمات دي ماتحملتش، جرب تاني")
            r |= written(x)
        else:
            ls = lyrics.plain(str(j.get("text", ""))[:40000].splitlines())
            if not ls: return fail("الصق الكلمات الأول")
            r |= dict(lines=ls, by="pasted", credit="")
        save(r); return {}

    @app.post(f"/api/review/{ID}/audio")
    def attach(i):
        r = pending(i); tmp, _, ext, _ = body(); dst = inbox / f"{i}{ext}"
        if r.get("src") and r["src"] != dst.name: (inbox / r["src"]).unlink(missing_ok=True)
        shutil.move(tmp, dst); r["src"] = dst.name; save(r); return {}

    @app.post(f"/api/review/{ID}/listen")
    def write_down(i): r = pending(i); return queue(i, r["title"], "listen")

    @app.post(f"/api/review/{ID}")
    def approve(i): r = pending(i); return queue(i, r["title"], "make")

    @app.delete(f"/api/review/{ID}")
    def reject(i):
        r = pending(i)
        if (jobs.get(i) or {}).get("state") in ("wait", "work"): return fail("الدف بيتركب دلوقتي. استنى لما يخلص وامسحها")
        if r:
            for f in ([inbox / r["src"]] if r.get("src") else []) + [review / f"{i}.json"]: f.unlink(missing_ok=True)
            commit()
        jobs.pop(i, None); return {}

    @app.delete(f"/api/songs/{ID}")
    def erase(i):
        shutil.rmtree(songs_dir / i, ignore_errors=True)
        with writing:
            for f, d in ((rated, stars()), (clapped, claps()), (trimmed, cuts())):  # the same file uploaded again starts clean
                if d.pop(i, None) is not None: t = f.with_suffix(".tmp"); t.write_text(json.dumps(d)); t.rename(f)
        commit(); return {}

    @app.get(f"/s/{ID}/<f:re:(meta.json|(voice|daf|light|original).m4a)>")
    def part(i, f):
        if not (songs_dir / i / f).exists(): reload()
        r = static_file(f, str(songs_dir / i)); r.set_header("Cache-Control", "private, max-age=31536000, immutable"); return r

    return app
