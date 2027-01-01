from app.clock import Clock, FakeClock
from app.engines.ffmpeg_engine import FFmpegEngine
from app.estimator import Estimator, normalize_model
from app.gpu import FakeGPU, GpuMonitor
from app.logs import explain_error
from app.media import write_mp4_placeholder, write_png, write_wav
from app.queue import JobQueue, gpu_job
from app.recycle import RecycleBin
from app.settings import SettingsStore, default_data_dir
from app.validation import validate_music_settings, validate_video_settings
from app.workflows import check_against_object_info, fill_workflow
from app.yaml_sync import ExtraPathsSync, load_yaml, section_name_for
from app.db import Database


def test_clock_and_aliases():
    clock = Clock()
    assert clock.time() > 0
    fake = FakeClock()
    fake.set(fake.time() + 3)
    assert normalize_model("Klein") == "flux2-klein"
    assert normalize_model("something-else") == "something-else"


def test_estimator_video_music_and_queue_finish(db):
    est = Estimator(db)
    video = est.estimate("video", model="ltx-2.5", frames=49, steps=20, width=832, height=480)
    music = est.estimate("music", model="stable-audio-open", length=20, takes=2)
    image = est.estimate("image", model="flux1-dev-gguf", width=1024, height=1024, steps=20, count=1)
    assert video.seconds > 60
    assert music.seconds > 0
    assert image.seconds > 10
    total = est.queue_finish_seconds(
        [
            {"status": "running", "remaining_seconds": 10},
            {"status": "queued", "estimate_seconds": 5},
        ]
    )
    assert total == 15


def test_validation_video_music():
    video = validate_video_settings({"model": "wan-2.2", "frames": 48, "width": 830, "height": 478})
    assert video["frames"] == 49
    music = validate_music_settings({"model": "stable-audio-open", "length": 90, "takes": 9})
    assert music["length"] == 47
    assert music["takes"] == 4


def test_workflows_and_yaml(tmp_path):
    wf = fill_workflow("video", "wan", {"prompt": "x", "width": 832, "height": 480, "steps": 8, "seed": -1})
    assert wf
    assert fill_workflow("upscale", "realesrgan", {"start_image_name": "input.png"})
    problems = check_against_object_info({"1": {"class_type": "Nope", "inputs": {}}}, {})
    assert problems
    yaml_path = tmp_path / "extra_model_paths.yaml"
    sync = ExtraPathsSync(yaml_path)
    folder = tmp_path / "models"
    folder.mkdir()
    sync.add_folder(folder)
    assert yaml_path.exists()
    data = load_yaml(yaml_path)
    assert data
    assert section_name_for(folder).startswith("lumen_")
    assert section_name_for(tmp_path / "drive_E" / "AI" / "Models") == "lumen_e_drive"
    missing = ExtraPathsSync(None)
    assert missing.sync_folders([])["ok"] is False


def test_media_helpers(tmp_path):
    png = write_png(tmp_path / "a.png", 64, 64, "hi", 2)
    wav = write_wav(tmp_path / "a.wav", 0.2)
    mp4 = write_mp4_placeholder(tmp_path / "a.mp4", FFmpegEngine(), seconds=0.4, width=160, height=120)
    assert png.exists() and wav.exists() and mp4.exists()


def test_gpu_monitor_with_fake_smi(tmp_path, monkeypatch):
    import os

    if os.name == "nt":
        script = tmp_path / "nvidia-smi.cmd"
        script.write_text("@echo off\r\necho NVIDIA GeForce RTX 3070, 1900, 8192, 12, 48, 45\r\n", encoding="utf-8")
    else:
        script = tmp_path / "nvidia-smi"
        script.write_text("#!/bin/sh\necho 'NVIDIA GeForce RTX 3070, 1900, 8192, 12, 48, 45'\n", encoding="utf-8")
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ.get("PATH", ""))
    mon = GpuMonitor(nvidia_smi=str(script))
    stats = mon.sample()
    assert stats.available
    assert mon.free_vram_mb() > 0
    fake = FakeGPU()
    fake.acquire("1")
    fake.release("1")
    assert fake.owner is None


def test_settings_and_errors(tmp_path):
    db = Database(tmp_path / "s.sqlite")
    store = SettingsStore(db, tmp_path / "data")
    store.update({"theme": "light", "comfyui_root": str(tmp_path)})
    assert store.get("theme") == "light"
    assert store.extra_model_paths_file() is not None
    assert default_data_dir()
    info = explain_error("CUDA out of memory")
    assert "VRAM" in info["title"]
    refused = explain_error("connection refused")
    assert refused["title"]


def test_queue_progress_and_worker(db, fake_gpu, estimator, logs, clock):
    q = JobQueue(db=db, gpu=fake_gpu, estimator=estimator, logs=logs, clock=clock)
    job = q.add(gpu_job("klein"))
    q.tick()
    q.update_progress(job, 0.5, "halfway")
    clock.advance(2)
    snap = q.get(job)
    assert snap["progress"] == 0.5
    q.complete(job, outputs=["out.png"])
    assert q.state(job) == "done"
    q.start_worker(interval=0.05)
    q.stop_worker()


def test_recycle_bin_fallback(tmp_path, monkeypatch):
    target = tmp_path / "gone.safetensors"
    target.write_bytes(b"x")
    bin_ = RecycleBin()
    monkeypatch.setattr("app.recycle.RecycleBin.send", RecycleBin.send)
    # Force fallback by making send2trash fail.
    import send2trash as s2t

    def boom(_path):
        raise RuntimeError("no trash")

    monkeypatch.setattr(s2t, "send2trash", boom)
    bin_.send(target)
    assert not target.exists()
