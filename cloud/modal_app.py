"""modal deploy cloud/modal_app.py — الموقع، المحرك على معالج عادي (كارت الشاشة عند Modal محتاج بطاقة دفع)، وقرص دايم للأغاني"""
import modal
app = modal.App("daf"); disk = modal.Volume.from_name("daf-songs", create_if_missing=True); jobs = modal.Dict.from_name("daf-jobs", create_if_missing=True)
SKIP = ["**/.venv", "**/site-data", "**/online", "**/cache", "**/__pycache__"]


EARS = "faster-whisper==1.2.1"


def ears():
    from faster_whisper import WhisperModel
    WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")


def warm():  # the models live in the image: no download while someone waits
    from demucs.pretrained import get_model
    from beat_this.inference import Audio2Beats
    get_model("htdemucs_ft"); Audio2Beats("final0", "cpu", dbn=False)


code = lambda im: im.add_local_dir("program", "/app/program", ignore=SKIP).add_local_dir("cloud", "/app/cloud", ignore=SKIP)
engine = code(modal.Image.debian_slim(python_version="3.12").apt_install("ffmpeg").pip_install("torch==2.16.0", "torchaudio==2.11.1", index_url="https://download.pytorch.org/whl/cpu").pip_install_from_requirements("program/requirements.txt").run_function(warm).pip_install(EARS).run_function(ears))
light = code(modal.Image.debian_slim(python_version="3.12").pip_install("bottle==0.13.5"))


@app.function(image=engine, volumes={"/data": disk}, cpu=(8, 8), memory=8192, timeout=2700, max_containers=1, scaledown_window=5)
def process(step, i, name):
    import sys; sys.path.insert(0, "/app/cloud"); import torch, work; torch.set_num_threads(8)
    disk.reload(); getattr(work, dict(listen="listen", make="run")[step])("/data", jobs, i, name, disk.commit)


@app.function(image=engine, cpu=(8, 8), memory=8192, timeout=2700, max_containers=1, scaledown_window=5)
def split(data):
    """a recording that takes the place of one already in the library: its separated parts and its beat come back, nothing is saved here"""
    import sys, tempfile, subprocess, io; sys.path.insert(0, "/app/program"); import torch, numpy as np, daf; from pathlib import Path; torch.set_num_threads(8)
    p = Path(tempfile.mkdtemp()) / "song.m4a"; p.write_bytes(data); y = daf.load(p); st = daf.separate(y); e, n, bpm, fixed = daf.bars(y, st["drums"]); f = io.BytesIO(); np.savez(f, e=e, n=n, bpm=bpm, fixed=fixed); out = {"beat.npz": f.getvalue()}
    for k in ("vocals", "drums", "bass"): out[k + ".flac"] = subprocess.run([daf.FF, "-v", "error", "-f", "f32le", "-ar", str(daf.SR), "-ac", "2", "-i", "-", "-f", "flac", "-"], input=(st[k] * .5).T.astype("<f4").tobytes(), capture_output=True, check=True).stdout  # half level: nothing clips
    return out


@app.function(image=light, volumes={"/data": disk}, max_containers=1, timeout=600, scaledown_window=120)
@modal.concurrent(max_inputs=30)
@modal.wsgi_app()
def site():
    import sys; sys.path.insert(0, "/app/cloud"); import web
    def reload():
        try: disk.reload()
        except RuntimeError: pass  # a file is being streamed right now: the page asks again in a second
    return web.make("/data", "/app/program/site", jobs, process.spawn, disk.commit, reload)
