import os
import sys
from pathlib import Path

from app.studio import Studio
from app.workflows import fill_workflow
from tests.mocks.fake_comfy import start_fake_comfy


def _write_python(root: Path) -> None:
    if os.name == "nt":
        bindir = root / "Scripts"
        bindir.mkdir(parents=True, exist_ok=True)
        (bindir / "python.cmd").write_text(f'@echo off\r\n"{sys.executable}" %*\r\n', encoding="utf-8")
    else:
        py = root / "python"
        py.write_text(f"#!/bin/sh\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
        py.chmod(0o755)


def _engine(tmp_path: Path) -> Path:
    engine = tmp_path / "voice"
    engine.mkdir()
    _write_python(engine)
    (engine / "clone.py").write_text(
        "import argparse, wave, math, struct\n"
        "p=argparse.ArgumentParser(); p.add_argument('--ref'); p.add_argument('--ref-text-file'); p.add_argument('--script'); p.add_argument('--out'); p.add_argument('--seed'); p.add_argument('--speed')\n"
        "a=p.parse_args()\n"
        "w=wave.open(a.out,'w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)\n"
        "w.writeframes(b''.join(struct.pack('<h', 1000) for _ in range(1600))); w.close()\n"
        "print('DONE')\n",
        encoding="utf-8",
    )
    ref = engine / "ref"
    ref.mkdir()
    (ref / "ref_main.wav").write_bytes(b"RIFF")
    (ref / "corey_ref_seg.txt").write_text("ref", encoding="utf-8")
    return engine


def test_voice_and_whisper_real_paths(tmp_path):
    engine = _engine(tmp_path)
    whisper = tmp_path / "whisper"
    whisper.mkdir()
    _write_python(whisper)
    script = tmp_path / "fake_transcribe.py"
    script.write_text(
        "import argparse\nfrom pathlib import Path\n"
        "p=argparse.ArgumentParser(); p.add_argument('--audio'); p.add_argument('--out'); p.add_argument('--model')\n"
        "a=p.parse_args(); Path(a.out).write_text('hello cube\\n'); print('progress 100%')\n",
        encoding="utf-8",
    )
    studio = Studio(data_dir=tmp_path / "data", mock=False)
    studio.mock = False
    studio.settings.update({
        "f5_tts_venv": str(engine),
        "whisper_venv": str(whisper),
        "whisper_script": str(script),
        "mock_engines": False,
    })
    studio.refresh_clients()
    studio.mock = False
    studio.start()
    voice = studio.generate_voice(engine="f5-tts", text="Hello from the studio", voice_ref="current", seed=3)
    vres = studio.wait(voice, timeout=20)
    assert vres["status"] == "done", vres.get("error")
    assert Path(vres["output_paths"][0]).is_file()
    audio = Path(vres["output_paths"][0])
    job = studio.transcribe(path=str(audio))
    tres = studio.wait(job, timeout=20)
    studio.stop()
    assert tres["status"] == "done", tres.get("error")
    assert "hello cube" in Path(tres["output_paths"][0]).read_text(encoding="utf-8")


def test_real_comfy_collects_copied_output(tmp_path):
    server, url = start_fake_comfy()
    try:
        studio = Studio(data_dir=tmp_path / "data", mock=False)
        studio.mock = False
        studio.settings.set("mock_engines", False)
        studio.settings.set("comfyui_url", url)
        studio.settings.set("comfyui_root", str(tmp_path / "comfy"))
        studio.refresh_clients()
        studio.mock = False
        studio.comfy.base_url = url
        out = studio.comfy_output_dir()
        out.mkdir(parents=True, exist_ok=True)
        import os
        os.environ["LUMEN_FAKE_COMFY_OUT"] = str(out)
        studio.start()
        job = studio.generate_image(model="flux2-klein", prompt="cube", width=512, height=512, steps=4, count=1, seed=1)
        result = studio.wait(job, timeout=15)
        studio.stop()
        os.environ.pop("LUMEN_FAKE_COMFY_OUT", None)
        assert result["status"] == "done", result.get("error")
        assert Path(result["output_paths"][0]).is_file()
    finally:
        server.shutdown()


def test_framepack_and_ltx25_workflows():
    fp = fill_workflow("video", "framepack", {"prompt": "go", "start_image_name": "a.png", "length": 2, "seed": 1})
    assert fp["3"]["class_type"] == "FramePackSampler"
    ltx = fill_workflow("video", "ltx-2.5", {"prompt": "go", "start_image_name": "a.png", "frames": 49, "seed": 1, "audio": True})
    assert ltx["1"]["class_type"] == "UnetLoaderGGUF"
    assert "33" in ltx
