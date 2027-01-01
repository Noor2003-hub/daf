"""one song on any computer: python cloud/one.py <file> <title> <out>   →   <out>/s/<id>/{meta.json,voice,daf,light,original.m4a}"""
import hashlib, json, sys, time, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import work, torch, os
src, title, root = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]); torch.set_num_threads(os.cpu_count())
i = hashlib.sha1(src.read_bytes()).hexdigest()[:12]; now = time.time()
for d in ("s", "r", "in"): (root / d).mkdir(parents=True, exist_ok=True)
shutil.copy(src, root / "in" / f"{i}{src.suffix.lower()}")
(root / "r" / f"{i}.json").write_text(json.dumps(dict(id=i, title=title, at=now, lines=[], src=f"{i}{src.suffix.lower()}"), ensure_ascii=False), encoding="utf8")
jobs = {i: dict(title=title, at=now, state="wait")}; work.run(root, jobs, i, title, lambda: None); print(jobs.get(i), f"{time.time() - now:.0f}s")
if not (root / "s" / i / "meta.json").exists(): sys.exit(1)
