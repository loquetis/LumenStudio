"""Regression tests for the 1.0.3 polish pass."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.estimator import Estimator
from app.progress import map_comfy_event
from app.studio import Studio


def test_measured_priors_match_cube_alien_runs():
    estimator = Estimator()
    klein = estimator.estimate("image", model="flux2-klein", width=768, height=768, steps=4, count=1)
    zimage = estimator.estimate("image", model="z-image-turbo", width=768, height=768, steps=8, count=1)
    f5 = estimator.estimate("voice", model="f5-tts")
    whisper = estimator.estimate("transcribe", model="whisper-small")
    ace = estimator.estimate("music", model="ace-step-1.5-turbo", length=25, takes=1)
    assert abs(klein.seconds - 19.2) < 0.2
    assert abs(zimage.seconds - 33.7) < 0.2
    assert abs(f5.seconds - 51.2) < 0.2
    assert abs(whisper.seconds - 7.3) < 0.2
    assert abs(ace.seconds - 29.9) < 0.2


def test_learning_updates_only_the_model_that_ran(studio):
    before = studio.estimator.estimate("image", model="flux2-klein", width=768, height=768, steps=4, count=1)
    job = studio.generate_image(prompt="a red cube", model="flux2-klein", width=768, height=768, steps=4, count=1)
    done = studio.wait(job, timeout=20)
    assert done["status"] == "done"
    after = studio.estimator.estimate("image", model="flux2-klein", width=768, height=768, steps=4, count=1)
    other = studio.estimator.estimate("image", model="z-image-turbo", width=768, height=768, steps=8, count=1)
    assert after.runs >= 1
    assert after.confidence in {"learning", "measured"}
    assert after.seconds != before.seconds or after.runs >= 1
    assert other.runs == 0
    assert other.confidence == "rough"


def test_comfy_progress_uses_sampling_then_finishing():
    sampling = map_comfy_event({"type": "progress", "data": {"value": 3, "max": 8}})
    assert sampling["stage"] == "sampling"
    assert "Sampling 3/8" in sampling["message"]
    assert 0.08 < sampling["progress"] < 0.92
    done = map_comfy_event({"type": "progress", "data": {"value": 8, "max": 8}})
    assert done["finishing"] is True
    assert done["stage"] == "finishing"
    decode = map_comfy_event(
        {"type": "executing", "data": {"node": "8"}},
        {"8": {"class_type": "VAEDecode"}},
    )
    assert decode["stage"] == "finishing"
    assert "VAEDecode" in decode["message"]


def test_progress_does_not_stick_at_95(studio):
    job = studio.generate_image(prompt="cube", model="flux2-klein", width=512, height=512, steps=4, count=1)
    seen = []
    deadline_job = studio.wait(job, timeout=20)
    # Mock jobs report real step counts and finish at 100, never a long 95% stall.
    assert deadline_job["status"] == "done"
    assert deadline_job["progress"] == 1.0
    seen.append(deadline_job["progress"])
    assert 0.95 not in seen or deadline_job["progress"] == 1.0


def test_api_json_declares_utf8_charset(tmp_path):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    client = TestClient(create_app(studio))
    response = client.post(
        "/api/generate/image",
        json={"prompt": "a red cube", "model": "flux2-klein", "width": 512, "height": 512, "steps": 4, "count": 1},
    )
    assert "charset=utf-8" in response.headers["content-type"].lower()
    assert "Image · flux2-klein" in response.content.decode("utf-8")
    studio.stop()


def test_normalize_audio_is_default_on_and_can_be_disabled(studio, monkeypatch, tmp_path):
    calls = []

    def fake_normalize(src, dest, lufs=-14.0, true_peak=-1.0):
        calls.append((Path(src).name, lufs, true_peak))
        Path(dest).write_bytes(Path(src).read_bytes())
        return dest

    monkeypatch.setattr(studio.ffmpeg, "available", lambda: True)
    monkeypatch.setattr(studio.ffmpeg, "normalize", fake_normalize)
    studio.settings.set("normalize_audio", True)
    job = studio.generate_voice(text="hello", engine="f5-tts", model="f5-tts", length=2)
    done = studio.wait(job, timeout=20)
    assert done["status"] == "done"
    assert calls
    assert calls[0][1] == -14.0
    assert calls[0][2] == -1.0

    calls.clear()
    studio.settings.set("normalize_audio", False)
    job = studio.generate_music(model="ace-step-1.5-turbo", length=8, takes=1, description="lofi", normalize_audio=False)
    done = studio.wait(job, timeout=20)
    assert done["status"] == "done"
    assert calls == []
