"""modal deploy cloud/modal_app.py — الموقع، المحرك على كارت شاشة، وقرص دايم للأغاني"""
import modal
app = modal.App("daf"); disk = modal.Volume.from_name("daf-songs", create_if_missing=True); jobs = modal.Dict.from_name("daf-jobs", create_if_missing=True)
SKIP = ["**/.venv", "**/site-data", "**/online", "**/cache", "**/__pycache__"]


def warm():  # the models live in the image: no download while someone waits
    from demucs.pretrained import get_model
    from beat_this.inference import Audio2Beats
    get_model("htdemucs_ft"); Audio2Beats("final0", "cpu", dbn=False)


code = lambda im: im.add_local_dir("program", "/app/program", ignore=SKIP).add_local_dir("cloud", "/app/cloud", ignore=SKIP)
engine = code(modal.Image.debian_slim(python_version="3.12").apt_install("ffmpeg").pip_install_from_requirements("program/requirements.txt").run_function(warm))
light = code(modal.Image.debian_slim(python_version="3.12").pip_install("bottle==0.13.5"))


@app.function(image=engine, volumes={"/data": disk}, gpu="T4", cpu=4, memory=16384, timeout=1200, max_containers=2, scaledown_window=60)
def process(i, src, name):
    import sys; sys.path.insert(0, "/app/cloud"); import work
    disk.reload(); work.run("/data", jobs, i, src, name, disk.commit)


@app.function(image=light, volumes={"/data": disk}, max_containers=1, timeout=600, scaledown_window=120)
@modal.concurrent(max_inputs=30)
@modal.wsgi_app()
def site():
    import sys; sys.path.insert(0, "/app/cloud"); import web
    def reload():
        try: disk.reload()
        except RuntimeError: pass  # a file is being streamed right now: the page asks again in a second
    return web.make("/data", "/app/program/site", jobs, process.spawn, disk.commit, reload)
