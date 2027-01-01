"""End-to-end Topic to Video with fake LLM, ComfyUI, TTS and whisper, assembled by ffmpeg."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from app.studio import Studio
from tests.mocks.fake_comfy import start_fake_comfy
from tests.mocks.fake_llm import start_fake_llm


def _write_python(bindir: Path) -> Path:
    bindir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        python = bindir / "python.cmd"
        python.write_text(f'@echo off\r\n"{sys.executable}" %*\r\n', encoding="utf-8")
        return python
    python = bindir / "python"
    python.write_text(f"#!/bin/sh\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
    python.chmod(0o755)
    return python


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="ffmpeg required")
def test_autovideo_pipeline_with_fake_engines(tmp_path):
    llm, llm_url = start_fake_llm()
    comfy, comfy_url = start_fake_comfy()
    out = tmp_path / "comfy-out"
    out.mkdir()
    os.environ["LUMEN_FAKE_COMFY_OUT"] = str(out)
    try:
        voice = tmp_path / "voice"
        _write_python(voice / ("Scripts" if os.name == "nt" else "bin"))
        (voice / "clone.py").write_text(
            "import argparse, math, struct, wave\n"
            "from pathlib import Path\n"
            "p=argparse.ArgumentParser(); p.add_argument('--ref'); p.add_argument('--ref-text-file'); "
            "p.add_argument('--script'); p.add_argument('--out'); p.add_argument('--seed'); p.add_argument('--speed')\n"
            "a=p.parse_args(); path=Path(a.out); path.parent.mkdir(parents=True, exist_ok=True)\n"
            "rate=16000; n=rate\n"
            "w=wave.open(str(path),'w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)\n"
            "w.writeframes(b''.join(struct.pack('<h', int(6000*math.sin(i/8))) for i in range(n))); w.close()\n"
            "print('progress 100%')\n",
            encoding="utf-8",
        )
        ref = voice / "ref"
        ref.mkdir()
        (ref / "ref_main.wav").write_bytes(b"RIFF")
        (ref / "corey_ref_seg.txt").write_text("hello", encoding="utf-8")
        whisper = tmp_path / "whisper"
        _write_python(whisper / ("Scripts" if os.name == "nt" else "bin"))
        script = tmp_path / "fake_whisper.py"
        script.write_text(
            "import argparse\nfrom pathlib import Path\n"
            "p=argparse.ArgumentParser(); p.add_argument('--audio'); p.add_argument('--out'); p.add_argument('--model')\n"
            "a=p.parse_args(); Path(a.out).write_text('A red cube waits in the rain.\\n', encoding='utf-8')\n"
            "print('progress 100%')\n",
            encoding="utf-8",
        )
        studio = Studio(data_dir=tmp_path / "data", mock=False)
        studio.settings.update(
            {
                "lmstudio_url": llm_url,
                "comfyui_url": comfy_url,
                "comfyui_root": str(tmp_path),
                "f5_tts_venv": str(voice),
                "whisper_venv": str(whisper),
                "whisper_script": str(script),
                "mock_engines": False,
            }
        )
        studio.refresh_clients()
        studio.comfy_output_dir = lambda: out  # type: ignore[method-assign]
        studio.start()
        job = studio.start_autovideo(
            topic="red cubes",
            length_seconds=16,
            scene_count=2,
            fully_automatic=True,
            music=True,
            captions=True,
            image_model="flux2-klein",
        )
        done = studio.wait(job, timeout=60)
        studio.stop()
        assert done["status"] == "done", done.get("error")
        video = Path(done["output_paths"][0])
        assert video.suffix == ".mp4"
        assert video.is_file() and video.stat().st_size > 1000
        assert (video.parent / "title.txt").is_file()
        assert (video.parent / "captions.srt").is_file()
        children = [item for item in studio.queue.list_jobs() if item.get("parent_id") == job["id"]]
        assert {child["settings"]["stage"] for child in children} >= {"script", "scenes", "voice", "assemble"}
    finally:
        llm.shutdown()
        comfy.shutdown()
        os.environ.pop("LUMEN_FAKE_COMFY_OUT", None)
