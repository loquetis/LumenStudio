"""Regression tests for the 1.0.1 real-PC fixes."""

from __future__ import annotations

import os
from pathlib import Path

from app.engines.voice import build_clone_command, resolve_voice_ref
from app.gpu import GpuMonitor
from app.proc import CREATE_NO_WINDOW, no_window_flags
from app.settings import SUGGESTED_PATHS
from app.studio import Studio
from app.workflows import check_against_object_info, fill_workflow
from tests.mocks.fake_comfy import OBJECT_INFO


def test_windows_subprocess_flag_helper(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    assert no_window_flags() == CREATE_NO_WINDOW
    monkeypatch.setattr(os, "name", "posix")
    assert no_window_flags() == 0


def test_gpu_sample_passes_no_window_and_caches(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(kwargs.get("creationflags"))

        class R:
            returncode = 0
            stdout = "NVIDIA GeForce RTX 3070, 1900, 8192, 12, 48, 45\n"

        return R()

    monkeypatch.setattr("app.proc.subprocess.run", fake_run)
    monkeypatch.setattr("app.gpu.shutil.which", lambda _name: "nvidia-smi")
    mon = GpuMonitor(nvidia_smi="nvidia-smi", cache_seconds=30)
    first = mon.sample()
    second = mon.sample()
    assert first.available and second.available
    assert mon.sample_calls == 1
    assert calls == [no_window_flags()]


def test_voice_clone_command_uses_reference_files(tmp_path):
    engine = tmp_path / "voice-clone"
    engine.mkdir()
    (engine / "python").write_text("#!/bin/sh\n", encoding="utf-8")
    (engine / "clone.py").write_text("print('ok')\n", encoding="utf-8")
    ref = engine / "ref"
    ref.mkdir()
    (ref / "ref_main.wav").write_bytes(b"RIFF")
    (ref / "corey_ref_seg.txt").write_text("hello", encoding="utf-8")
    settings = {"f5_tts_venv": str(engine), "voice_ref": "current"}
    wav, txt = resolve_voice_ref(settings, "current")
    assert wav.name == "ref_main.wav"
    cmd = build_clone_command(engine, wav, txt, tmp_path / "script.txt", tmp_path / "out.wav", seed=7)
    assert "--ref" in cmd and "--ref-text-file" in cmd and "--script" in cmd and "--out" in cmd
    assert "generate.py" not in " ".join(cmd)


def test_whisper_suggested_path_and_shipped_script():
    assert SUGGESTED_PATHS["whisper_venv"].replace("/", "\\").endswith(r"workspace\buildtools\whisper-venv")
    script = Path("app/tools/transcribe.py")
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    assert "faster_whisper" in text
    assert "--audio" in text


def test_frozen_build_finds_bundled_transcribe_script(monkeypatch, tmp_path):
    from app.paths import transcribe_script_path

    bundled = tmp_path / "app" / "tools"
    bundled.mkdir(parents=True)
    script = bundled / "transcribe.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setattr("app.paths.sys._MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr("app.paths.sys.frozen", True, raising=False)
    assert transcribe_script_path() == script.resolve()
    build = Path("scripts/build_windows.ps1").read_text(encoding="utf-8")
    assert "app/tools/transcribe.py;app/tools" in build
    spec = Path("packaging/lumen_studio.spec").read_text(encoding="utf-8")
    assert "app/tools/transcribe.py" in spec


def test_per_model_workflows_use_real_nodes():
    klein = fill_workflow("image", "flux2-klein", {"prompt": "fox", "width": 1024, "height": 1024, "steps": 4, "seed": 1})
    assert klein["70"]["inputs"]["unet_name"] == "flux-2-klein-4b-fp8.safetensors"
    assert klein["71"]["class_type"] == "CLIPLoader"
    zimage = fill_workflow("image", "z-image-turbo", {"prompt": "fox", "width": 1024, "height": 1024, "steps": 8, "seed": 1})
    assert zimage["1"]["inputs"]["unet_name"] == "z_image_turbo_bf16.safetensors"
    jug = fill_workflow("image", "juggernaut-xi", {"prompt": "fox", "width": 1024, "height": 1024, "steps": 20, "seed": 1})
    assert jug["1"]["class_type"] == "CheckpointLoaderSimple"
    pony = fill_workflow("image", "pony-realism", {"prompt": "fox", "width": 1024, "height": 1024, "steps": 20, "seed": 1})
    assert "pony" in pony["1"]["inputs"]["ckpt_name"].lower()
    gguf = fill_workflow("image", "flux1-dev-gguf", {"prompt": "fox", "width": 1024, "height": 1024, "steps": 20, "seed": 1})
    assert gguf["1"]["class_type"] == "UnetLoaderGGUF"
    wan = fill_workflow("video", "wan-2.2-ti2v-5b", {"prompt": "clip", "width": 832, "height": 480, "frames": 49, "steps": 20, "seed": 1})
    assert wan["6"]["inputs"]["clip"] == ["38", 0]
    assert wan["38"]["inputs"]["type"] == "wan"
    ace = fill_workflow("music", "ace-step-1.5-turbo", {"description": "lofi", "length": 20, "seed": 1})
    assert ace["94"]["class_type"] == "TextEncodeAceStepAudio1.5"
    sao = fill_workflow("music", "stable-audio-open", {"description": "rain", "length": 10, "seed": 1})
    assert sao["4"]["inputs"]["ckpt_name"] == "stable-audio-open-1.0.safetensors"
    ltx = fill_workflow("video", "ltx-video-2b", {"prompt": "clip", "start_image_name": "start.png", "frames": 49, "seed": 1, "width": 768, "height": 432})
    assert ltx["6"]["class_type"] == "LTXVImgToVideo"
    for workflow in (klein, zimage, jug, pony, gguf, wan, ace, sao, ltx):
        assert check_against_object_info(workflow, OBJECT_INFO) == []
    missing = check_against_object_info(klein, {})
    assert missing and "UNETLoader" in missing[0]


def test_real_mode_does_not_silently_mock(tmp_path):
    studio = Studio(data_dir=tmp_path / "real", mock=False)
    studio.mock = False
    studio.settings.set("mock_engines", False)
    studio.comfy.base_url = "http://127.0.0.1:9"
    studio.start()
    job = studio.generate_image(model="flux2-klein", prompt="a red cube", width=512, height=512, steps=4, count=1)
    result = studio.wait(job, timeout=15)
    studio.stop()
    assert result["status"] == "failed"
    assert "ComfyUI is not reachable" in (result.get("error") or "")
    assert not list((tmp_path / "real" / "outputs").glob("*.png"))


def test_comfy_outputs_resolve_full_paths(tmp_path):
    studio = Studio(data_dir=tmp_path / "paths", mock=True)
    out = tmp_path / "comfy-out"
    sub = out / "lumen"
    sub.mkdir(parents=True)
    src = sub / "shot.png"
    src.write_bytes(b"png")
    studio.settings.set("comfyui_root", str(tmp_path))
    # Force the resolver to use this folder by pointing comfy root at a layout without ComfyUI/.
    studio.comfy_output_dir = lambda: out  # type: ignore[method-assign]
    history = {"outputs": {"9": {"images": [{"filename": "shot.png", "subfolder": "lumen", "type": "output"}]}}}
    paths = studio._collect_comfy_outputs(history, 42)
    assert paths and Path(paths[0]).is_file()
    assert Path(paths[0]).name.endswith("shot.png")
    studio.stop()
