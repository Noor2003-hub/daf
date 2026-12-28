"""موقع «دف» على السيرفر: دخول بكلمة سر، رفع، ومكتبة محفوظة. المعالجة نفسها في modal_app.py"""
import hashlib, hmac, json, os, re, secrets, shutil, time, unicodedata, urllib.parse
from pathlib import Path
import flags
from bottle import Bottle, HTTPResponse, redirect, request, response, static_file

AUDIO = {".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".mov", ".webm", ".mkv"}
LIMIT, STALE, DAYS = 200 << 20, 3 * 3600, 180  # one song at a time, so a queue can wait
ID = "<i:re:[0-9a-f]{12}>"


def title(name):
    s = unicodedata.normalize("NFC", Path(name).stem); s = re.sub(r"^YTSave\.\w+_YouTube_Media_.{11}_", "", s); s = re.sub(r"_\d{3}_\d+k$", "", s)
    ar = " ".join(re.findall(r"[\u0600-\u06ff]+", s)); s = ar if len(ar) > 3 else re.sub(r"[-_]+", " ", s)
    return re.sub(r'[/\\:*?"<>|\x00-\x1f]', " ", s).strip(" .")[:80] or "أغنية"


def make(root, site, jobs, start, commit=lambda: None, reload=lambda: None, secure=True):
    """root: the lasting disk. jobs: a dict that the worker can also write. start(step, id, src, title): hand a song to the worker, to listen or to make"""
    root, site, app = Path(root), Path(site), Bottle(); songs_dir, inbox, review, auth = root / "s", root / "in", root / "r", root / "auth.json"
    for d in (songs_dir, inbox, review): d.mkdir(parents=True, exist_ok=True)
    tries = []; app.catchall = True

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

    @app.get("/lame.js")
    def lame(): return static_file("lame.js", str(site))

    @app.get("/api/songs")
    def songs():
        response.headers["Cache-Control"] = "no-store"; now = time.time(); waiting = {k: j for k, j in dict(jobs.items()).items()}
        there = lambda i: (songs_dir / i / "meta.json").exists() or (review / f"{i}.json").exists()
        if any(j["state"] == "done" and not there(j["song"]) for j in waiting.values()): reload()
        out = []
        for f in songs_dir.glob("*/meta.json"): m = json.loads(f.read_text(encoding="utf8")); out.append(dict(id=m["id"], title=m["title"], bpm=m["bpm"], length=m["length"], state="done", at=m["at"]))
        have = {s["id"] for s in out}; show = []; busy = {k for k, j in waiting.items() if j["state"] in ("wait", "work")}
        for f in review.glob("*.json"):
            r = json.loads(f.read_text(encoding="utf8"))
            if r["id"] not in have: have.add(r["id"]); r["id"] in busy or show.append(dict(id=r["id"], title=r["title"], at=r["at"], state="review", flags=sum(bool(flags.mark(x[2])) for x in r["lines"])))
        for k, j in waiting.items():
            if j["state"] == "done":
                if j["song"] in have: jobs.pop(k, None)
                else: show.append(j | dict(id=k, state="work", step="بحفظ"))
            elif j["state"] != "fail" and now - j["at"] > STALE: j = j | dict(state="fail", step="الأغنية وقفت في النص. جرب تاني"); jobs[k] = j; show.append(j | dict(id=k))
            else: show.append(j | dict(id=k))
        return {"songs": sorted(show, key=lambda j: -j["at"]) + sorted(out, key=lambda s: -s["at"])}

    def queue(i, src, t, step="listen"):
        j = jobs.get(i)
        if j and j["state"] in ("wait", "work") and time.time() - j["at"] < STALE: return {"id": i}
        jobs[i] = dict(title=t, state="wait", step="مستنية دورها", at=time.time()); start(step, i, src, t); return {"id": i}

    @app.post("/api/songs")
    def upload():
        if (request.content_type or "").startswith("application/json"):
            u = str((request.json or {}).get("url", "")).strip(); h = urllib.parse.urlparse(u)
            if h.scheme not in ("http", "https") or not h.netloc: return fail("اللينك ده مش مظبوط")
            return queue(hashlib.sha1(u.encode()).hexdigest()[:12], u, "أغنية من لينك")
        name = urllib.parse.unquote(request.query_string.partition("name=")[2]); ext = Path(name).suffix.lower()
        if ext not in AUDIO: return fail("النوع ده مش مدعوم. ارفع ملف صوت أو فيديو زي MP3 أو M4A")
        if not 0 < request.content_length <= LIMIT: return fail("الملف فاضي أو أكبر من 200 ميجا", 413)
        tmp = Path("/tmp") / f"up-{secrets.token_hex(8)}"; h = hashlib.sha1()
        with open(tmp, "wb") as f:
            body = request.body  # reading request.body again would start over
            while b := body.read(1 << 20): f.write(b); h.update(b)
        i = h.hexdigest()[:12]
        if (songs_dir / i / "meta.json").exists(): tmp.unlink(); return {"id": i, "have": True}
        if (review / f"{i}.json").exists(): tmp.unlink(); return {"id": i, "review": True}
        dst = inbox / f"{i}{ext}"; shutil.move(tmp, dst); commit(); return queue(i, dst.name, title(name))

    @app.delete(f"/api/jobs/{ID}")
    def dismiss(i):
        if (jobs.get(i) or {}).get("state") == "fail": jobs.pop(i, None)
        return {}

    def pending(i):
        f = review / f"{i}.json"
        if not f.exists(): reload()
        return json.loads(f.read_text(encoding="utf8")) if f.exists() else None

    @app.get(f"/api/review/{ID}")
    def words(i):
        r = pending(i); response.headers["Cache-Control"] = "no-store"
        if not r: return fail("الأغنية دي مش في المراجعة", 404)
        return dict(id=i, title=r["title"], length=r["length"], why=flags.WHY, lines=[dict(t=a, e=b, x=x, m=flags.mark(x)) for a, b, x in r["lines"]])

    @app.get(f"/r/{ID}.m4a")
    def listen(i):
        if not (review / f"{i}.m4a").exists(): reload()
        r = static_file(f"{i}.m4a", str(review)); r.set_header("Cache-Control", "private, no-cache"); return r

    @app.post(f"/api/review/{ID}")
    def approve(i):
        r = pending(i)
        if not r: return fail("الأغنية دي مش في المراجعة", 404)
        return queue(i, r["src"], r["title"], "make")

    @app.delete(f"/api/review/{ID}")
    def reject(i):
        r = pending(i)
        if (jobs.get(i) or {}).get("state") in ("wait", "work"): return fail("الدف بيتركب دلوقتي. استنى لما يخلص وامسحها")
        if r:
            for f in (inbox / r["src"], review / f"{i}.m4a", review / f"{i}.json"): f.unlink(missing_ok=True)
            commit()
        jobs.pop(i, None); return {}

    @app.delete(f"/api/songs/{ID}")
    def erase(i):
        shutil.rmtree(songs_dir / i, ignore_errors=True); commit(); return {}

    @app.get(f"/s/{ID}/<f:re:(meta.json|(voice|daf|light|original).m4a)>")
    def part(i, f):
        if not (songs_dir / i / f).exists(): reload()
        r = static_file(f, str(songs_dir / i)); r.set_header("Cache-Control", "private, max-age=31536000, immutable"); return r

    return app
