"""الكلمات المكتوبة: وصف الفيديو لو يوتيوب فتحه، وبعده LRCLIB (قاعدة كلمات مفتوحة، فيها توقيت كل سطر)"""
import concurrent.futures as cf, html, json, re, urllib.error, urllib.parse, urllib.request
import flags

NOISE = re.compile(r"official|music|video|audio|visuali[sz]er|lyrics?|lyric|clip|demo|version|remix|color?s|show|الفيديو|الرسمي|كليب|حصري|النسخ[ةه]|الديمو|كلمات|لاول|لأول|مر[ةه]|اغني[ةه]|أغني[ةه]|من فيلم|فيلم|\b(?:19|20)\d\d\b|4k|\bhd\b", re.I)
VID = re.compile(r"(?:youtu\.be/|[?&]v=|/shorts/|/embed/)([\w-]{11})")
words = lambda s: re.findall(r"[^\W_]+", flags.norm(s))


def get(url, wait=12):
    r = urllib.request.Request(url, headers={"User-Agent": "daf (personal song library)", "Accept-Language": "ar,en;q=0.8"})
    with urllib.request.urlopen(r, timeout=wait) as f: return f.read(4 << 20).decode("utf8", "replace")


def video(url):
    """(title, channel) from the public embed card, which YouTube serves to any site"""
    m = VID.search(url)
    if not m: return None
    try: j = json.loads(get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={m[1]}", safe="")))
    except (urllib.error.URLError, ValueError, TimeoutError): return None
    return j.get("title", ""), j.get("author_name", "")


def one(n):
    try: x = json.loads(get(f"https://lrclib.net/api/get/{int(n)}", 25))
    except (urllib.error.URLError, ValueError, TimeoutError): return None
    return x if x.get("plainLyrics") else None


def described(url):
    """lyrics inside the video's description. One plain page view: if YouTube says no, that is the answer"""
    m = VID.search(url)
    if not m: return None
    try: page = get(f"https://www.youtube.com/watch?v={m[1]}", 6)
    except (urllib.error.URLError, TimeoutError): return None
    d = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', page)
    return from_text(json.loads(f'"{d[1]}"')) if d else None


def from_text(text):
    """the longest run of lines that read like lyrics: no links, handles, hashtags or credits"""
    runs, run = [], []
    for l in text.splitlines() + ["http"]:
        l = l.strip()
        if re.search(r"https?:|www\.|[@#]|©|facebook|instagram|spotify|anghami|\S+@\S+|^[^:]{2,30}:\s*\S", l, re.I): runs.append(run); run = []
        elif l: run.append(l)
    best = max(runs, key=len, default=[])
    return best if len(best) >= 12 and sum(len(x) for x in best) / len(best) < 90 else None


def queries(title, channel=""):
    t = re.sub(r"[🏆\u200e-\u202f\u2066-\u2069]", " ", title); t = re.sub(r"^\s*\d+[.)]\s*", "", t); t = re.sub(r"\bprod\.?(?:\s+by)?\b[^|)\]]*", " ", t, flags=re.I)
    t = re.sub(r"[(\[][^)\]]*[)\]]", lambda m: " " if NOISE.search(m[0]) or re.search(r"ft|feat|with", m[0], re.I) else " " + m[0][1:-1] + " ", t)
    parts = [re.sub(r"\b(?:ft|feat)\.?\s[^|\-–]*", " ", NOISE.sub(" ", p), flags=re.I) for p in re.split(r"\s*(?:\|+|\s[Il]\s|/)\s*", t)]
    # one title often holds the name twice, in each script. Then every artist with every song name, whichever way round they were written
    out, who, what = [], [], []
    only = lambda p, r: " ".join(re.findall(r, p))
    for p in parts:
        side = [x for x in re.split(r"\s+[-–]\s+", re.sub(r"\s+مع\s.*", " ", p)) if x.strip()]
        for i, x in enumerate(side if len(side) > 1 else []):
            for r in (r"[A-Za-z0-9$&'’]+", r"[\u0600-\u06ff]+"):
                y = only(re.split(r"\s+(?:x|&|و)\s+", x, flags=re.I)[0], r)
                if y and y not in who + what: (what if i else who).append(y)
    for p in parts:
        lat, ar = " ".join(re.findall(r"[A-Za-z0-9$&'’]+", p)), " ".join(re.findall(r"[\u0600-\u06ff]+", p))
        for s in (lat, ar):
            if s and s not in out: out.append(s)
    ch = " ".join(re.findall(r"[^\W_]+", re.split(r"[-–|]| و", NOISE.sub(" ", channel))[0]))
    if ch: out = out + [f"{ch} {p}" for p in out if not set(words(ch)) & set(words(p))]
    cross = [f"{x} {y}" for x in who for y in what] + [y for y in what if len(y.split()) > 1]
    return list(dict.fromkeys(q for q in [q for q in out if len(q.split()) > 1] + cross + out if len(q) > 2))[:12]


def search(q):
    try: r = json.loads(get("https://lrclib.net/api/search?" + urllib.parse.urlencode(dict(q=q)), 25))
    except (urllib.error.URLError, ValueError, TimeoutError): return []
    return [x for x in r if x.get("plainLyrics") and not x.get("instrumental")]


def lines(x):
    if x.get("syncedLyrics"):
        out = [[int(m[1]) * 60 + float(m[2]), 0, m[3].strip()] for m in re.finditer(r"^\[(\d+):([\d.]+)\]\s*(.*)$", x["syncedLyrics"], re.M)]
        for a, b in zip(out, out[1:] + [[float(x.get("duration") or 0) or 9e3]]): a[1] = round(b[0], 2)
        return [l for l in out if l[2]]
    return plain(re.sub(r"\[\d+:[\d.]+\]", "", x["plainLyrics"]).splitlines())


plain = lambda ls: [[None, None, l.strip()] for l in ls if l.strip()]


def find(title, channel="", seconds=None):
    """the best few matches, best first. The song's own name has to be in the title we were given"""
    given = set(words(title + " " + channel)); seen = {}
    if len(given) < 2: return []  # one word alone names too many songs
    with cf.ThreadPoolExecutor(4) as ex:
        for got in ex.map(search, queries(title, channel)):
            for x in got:
                name, art = [w for w in words(NOISE.sub(" ", x["trackName"]))], words(x["artistName"])
                own = [w for w in name if w not in art and w not in ("ft", "feat", "x", "and")] or name
                hit = sum(w in given for w in own) / max(1, len(own)); who = any(w in given for w in art if len(w) > 2)
                if hit < .6 or (not who and hit < 1) or not (who or len(own) > 1): continue
                close = -min(1, abs((x.get("duration") or 0) - seconds) / 30) if seconds else 0
                score = hit + .8 * who + .3 * bool(x.get("syncedLyrics")) + close + min(.3, len(x["plainLyrics"].split()) / 1500)
                key = re.sub(r"\W", "", x["plainLyrics"])[:400]
                if key not in seen or seen[key][0] < score: seen[key] = (score, x)
    return [x for _, x in sorted(seen.values(), key=lambda s: -s[0])][:6]
