"""Studio facade: settings, queue, engines, projects, library and generation."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.arbiter import GpuArbiter
from app.clock import Clock
from app.db import Database
from app.demo import seed_demo
from app.engines.comfy import ComfyClient
from app.engines.ffmpeg_engine import FFmpegEngine
from app.engines.lmstudio import LMStudioClient
from app.engines.venv_runner import parse_progress, venv_python
from app.engines.voice import VoiceError, build_clone_command, engine_dir_for, resolve_voice_ref, run_clone
from app.proc import popen as proc_popen
from app.estimator import Estimator
from app.gpu import FakeGPU, GpuMonitor
from app.logs import LogBus, explain_error
from app.media import write_mp4_placeholder, write_png, write_wav
from app.queue import JobQueue
from app.recycle import RecycleBin
from app.registry import ModelRegistry
from app.settings import SettingsStore, default_data_dir
from app.validation import validate_image_settings, validate_music_settings, validate_video_settings
from app.version import APP_NAME, __version__
from app.workflows import check_against_object_info, fill_workflow
from app.yaml_sync import ExtraPathsSync


class Studio:
    def __init__(
        self,
        data_dir: str | Path | None = None,
        mock: bool = False,
        demo: bool = False,
        clock: Clock | None = None,
        gpu: GpuMonitor | None = None,
        recycle: RecycleBin | None = None,
    ) -> None:
        self.clock = clock or Clock()
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.data_dir / "lumen.sqlite")
        self.settings = SettingsStore(self.db, self.data_dir)
        if mock or demo:
            self.settings.set("mock_engines", True)
        if demo:
            self.settings.set("demo_mode", True)
        self.mock = bool(self.settings.get("mock_engines") or mock or demo)
        self.demo = bool(self.settings.get("demo_mode") or demo)
        log_dir = self.data_dir / "logs"
        self.logs = LogBus(self.db, clock=self.clock, log_dir=log_dir)
        self.logs.load_history()
        nvidia = self.settings.get("nvidia_smi") or "nvidia-smi"
        if gpu is not None:
            self.gpu = gpu
        elif self.mock:
            self.gpu = FakeGPU()
        else:
            self.gpu = GpuMonitor(nvidia_smi=nvidia)
        self.estimator = Estimator(self.db)
        yaml_path = self.settings.extra_model_paths_file()
        self.registry = ModelRegistry(
            self.db,
            recycle=recycle or RecycleBin(),
            yaml_sync=ExtraPathsSync(yaml_path) if yaml_path else ExtraPathsSync(self.data_dir / "extra_model_paths.yaml"),
            clock_time=self.clock.time,
        )
        self.ffmpeg = FFmpegEngine(
            ffmpeg=self.settings.get("ffmpeg_path") or "ffmpeg",
            ffprobe=self.settings.get("ffprobe_path") or "ffprobe",
        )
        self.comfy = ComfyClient(self.settings.get("comfyui_url") or "http://127.0.0.1:8188")
        self.lmstudio = LMStudioClient(self.settings.get("lmstudio_url") or "http://127.0.0.1:1235")
        self.arbiter = GpuArbiter(
            self.gpu,
            logs=self.logs,
            unloaders={
                "lmstudio": lambda: self.lmstudio.unload(self.settings.get("lmstudio_model")),
                "comfy": lambda: None if self.mock else self.comfy.free(),
            },
        )
        self.queue = JobQueue(
            db=self.db,
            gpu=self.gpu,
            estimator=self.estimator,
            logs=self.logs,
            clock=self.clock,
            runner=self._run_job,
            auto_start=False,
        )
        if self.demo:
            seed_demo(self)
        self.logs.emit(f"{APP_NAME} {__version__} ready", source="app")

    @property
    def output_dir(self) -> Path:
        path = Path(self.settings.get("output_dir") or (self.data_dir / "outputs"))
        path.mkdir(parents=True, exist_ok=True)
        return path

    def refresh_clients(self) -> None:
        self.comfy = ComfyClient(self.settings.get("comfyui_url") or "http://127.0.0.1:8188")
        self.lmstudio = LMStudioClient(self.settings.get("lmstudio_url") or "http://127.0.0.1:1235")
        self.ffmpeg = FFmpegEngine(
            ffmpeg=self.settings.get("ffmpeg_path") or "ffmpeg",
            ffprobe=self.settings.get("ffprobe_path") or "ffprobe",
        )
        yaml_path = self.settings.extra_model_paths_file() or (self.data_dir / "extra_model_paths.yaml")
        self.registry.yaml_sync = ExtraPathsSync(yaml_path)
        self.mock = bool(self.settings.get("mock_engines") or self.demo)

    def start(self) -> None:
        self.queue.start_worker()

    def stop(self) -> None:
        self.queue.stop_worker()

    def about(self) -> dict[str, Any]:
        return {"name": APP_NAME, "version": __version__, "mock": self.mock, "demo": self.demo}

    def dashboard(self) -> dict[str, Any]:
        assets = self.db.query("SELECT * FROM assets ORDER BY id DESC LIMIT 12")
        projects = self.list_projects()
        gpu = self.gpu.sample().to_dict()
        today = [a for a in assets]
        return {
            "greeting_name": self.settings.get("user_name") or "Corey",
            "gpu": gpu,
            "queue": self.queue.snapshot(),
            "projects": projects[:6],
            "recent_assets": assets,
            "counts": {
                "images": len([a for a in today if a["kind"] == "image"]),
                "videos": len([a for a in today if a["kind"] == "video"]),
                "songs": len([a for a in today if a["kind"] in {"music", "audio"}]),
            },
            "models": self.registry.list_models()[:8],
            "version": __version__,
        }

    def estimate(self, kind: str, settings: dict[str, Any]) -> dict[str, Any]:
        model = str(settings.get("model") or "")
        payload = dict(settings)
        payload.pop("model", None)
        payload.pop("kind", None)
        return self.estimator.estimate(kind, model=model, **payload).to_dict()

    def enqueue(self, kind: str, title: str, settings: dict[str, Any], gpu: bool = True) -> dict[str, Any]:
        job_id = self.queue.add(
            {
                "kind": kind,
                "title": title,
                "model": settings.get("model"),
                "settings": settings,
                "gpu": gpu,
                "project_id": settings.get("project_id"),
            }
        )
        return self.queue.get(job_id)

    def generate_image(self, **settings: Any) -> dict[str, Any]:
        settings = validate_image_settings(settings)
        title = settings.get("title") or f"Image · {settings.get('model') or 'model'}"
        return self.enqueue("image", title, settings, gpu=True)

    def generate_video(self, **settings: Any) -> dict[str, Any]:
        settings = validate_video_settings(settings)
        title = settings.get("title") or f"Video · {settings.get('model') or 'model'}"
        return self.enqueue("video", title, settings, gpu=True)

    def generate_music(self, **settings: Any) -> dict[str, Any]:
        settings = validate_music_settings(settings)
        title = settings.get("title") or f"Music · {settings.get('model') or 'model'}"
        return self.enqueue("music", title, settings, gpu=True)

    def generate_voice(self, **settings: Any) -> dict[str, Any]:
        title = settings.get("title") or f"Voice · {settings.get('engine') or settings.get('model') or 'tts'}"
        settings.setdefault("model", settings.get("engine") or "f5-tts")
        return self.enqueue("voice", title, settings, gpu=True)

    def transcribe(self, **settings: Any) -> dict[str, Any]:
        settings.setdefault("model", settings.get("whisper_model") or "whisper-small")
        return self.enqueue("transcribe", "Transcribe", settings, gpu=True)

    def start_autovideo(self, **settings: Any) -> dict[str, Any]:
        from app.autovideo.pipeline import AutoVideoPipeline

        topic = str(settings.get("topic") or "").strip()
        if not topic:
            raise ValueError("Enter a topic or subject.")
        settings["topic"] = topic
        settings.setdefault("length_seconds", 30)
        settings.setdefault("aspect", "16:9")
        settings.setdefault("fully_automatic", False)
        settings.setdefault("music", True)
        settings.setdefault("captions", True)
        settings.setdefault("voice_engine", "f5-tts")
        settings.setdefault("video_model", "kenburns")
        settings.setdefault("image_model", "flux2-klein")
        project = self.create_project(topic, "autovideo")
        settings["project_id"] = project["id"]
        estimate = AutoVideoPipeline(self).estimate_seconds(settings)
        job_id = self.queue.add(
            {
                "kind": "autovideo",
                "title": f"Auto Video · {topic}",
                "model": settings.get("video_model") or "kenburns",
                "settings": settings,
                "gpu": True,
                "project_id": project["id"],
                "estimate_seconds": estimate,
            }
        )
        settings["project_dir"] = str(AutoVideoPipeline(self).project_dir(self.queue.get(job_id)))
        self.queue._jobs[job_id]["settings"] = settings
        self.queue._persist(self.queue._jobs[job_id])
        return self.queue.get(job_id)

    def autovideo_state(self, job_id: int) -> dict[str, Any]:
        from app.autovideo.pipeline import AutoVideoPipeline

        job = self.queue.get(job_id)
        pipe = AutoVideoPipeline(self)
        state = pipe.load_state(job)
        children = [child for child in self.queue.list_jobs() if child.get("parent_id") == job_id]
        return {"job": job, "plan": state.get("plan"), "done": state.get("done") or [], "children": children, "project_dir": str(pipe.project_dir(job))}

    def approve_autovideo(self, job_id: int, plan: dict[str, Any] | None = None) -> dict[str, Any]:
        from app.autovideo.pipeline import AutoVideoPipeline

        return AutoVideoPipeline(self).approve(job_id, plan)

    def retry_autovideo(self, job_id: int) -> dict[str, Any]:
        from app.autovideo.pipeline import AutoVideoPipeline

        return AutoVideoPipeline(self).retry_failed(job_id)

    def upscale(self, **settings: Any) -> dict[str, Any]:
        settings.setdefault("model", "realesrgan-x4plus")
        return self.enqueue("upscale", "Upscale", settings, gpu=True)

    def wait(self, job: dict[str, Any] | int, timeout: float = 120.0) -> dict[str, Any]:
        job_id = job if isinstance(job, int) else int(job["id"])
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.queue.tick()
            current = self.queue.get(job_id)
            if current["status"] in {"done", "failed", "cancelled"}:
                current["output"] = (current.get("output_paths") or [None])[0]
                current["elapsed_seconds"] = current.get("elapsed_seconds") or 0
                return current
            time.sleep(0.05)
        raise TimeoutError(f"Job {job_id} did not finish")

    def _run_job(self, queue: JobQueue, job: dict[str, Any]) -> None:
        job_id = job["id"]
        kind = job["kind"]
        engine = {
            "image": "comfy",
            "video": "comfy",
            "music": "comfy",
            "upscale": "comfy",
            "sfx": "comfy",
            "voice": "voice",
            "transcribe": "whisper",
            "ffmpeg": "ffmpeg",
            "autovideo": "comfy",
        }.get(kind, "comfy")
        from app.arbiter import vram_needed_for

        model = str(job.get("model") or (job.get("settings") or {}).get("model") or "")
        vram = vram_needed_for(model, engine)
        prep = self.arbiter.prepare(
            engine,
            str(job_id),
            vram_needed_gb=vram,
            low_vram=bool(self.settings.get("low_vram")),
            model=model,
        )
        if prep.get("note"):
            self.logs.emit(prep["note"], source="gpu", level="info", job_id=job_id)
        try:
            if queue.cancelled(job_id):
                return
            if kind == "autovideo":
                from app.autovideo.pipeline import AutoVideoPipeline

                if not self.mock and not self._engine_ready(kind):
                    raise RuntimeError(self._engine_missing_message(kind))
                outputs = AutoVideoPipeline(self).run(queue, job)
                live = queue._jobs[job_id]
                if live.get("status") == "review":
                    return
            elif self.mock:
                outputs = self._run_mock(queue, job)
            else:
                self._ensure_engines(kind)
                if not self._engine_ready(kind):
                    raise RuntimeError(self._engine_missing_message(kind))
                outputs = self._run_real(queue, job)
            if queue.cancelled(job_id):
                return
            if kind in {"music", "voice", "sfx"}:
                outputs = self._normalize_audio_outputs(outputs, job_id, job)
            for path in outputs:
                self._record_asset(job, path)
            queue.complete(job_id, outputs)
        except Exception as exc:
            info = explain_error(str(exc))
            self.logs.emit(f"{info['title']}: {info['fix']}", source="app", level="error", job_id=job_id)
            queue.fail(job_id, str(exc))
        finally:
            self.arbiter.release(str(job_id), keep_warm=bool(self.settings.get("keep_warm")))

    def _ensure_engines(self, kind: str) -> None:
        if kind in {"image", "video", "music", "upscale", "sfx", "autovideo"} and not self.comfy.reachable():
            try:
                self.start_comfyui()
                self._wait_for(self.comfy.reachable, "ComfyUI")
            except Exception as exc:
                self.logs.emit(f"ComfyUI auto-start failed: {exc}", source="comfy", level="warning")
        if kind == "autovideo" and not self.lmstudio.reachable():
            self._load_lmstudio_model()

    def _wait_for(self, ready, label: str, seconds: float = 45.0) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if ready():
                return
            time.sleep(0.4)
        self.logs.emit(f"{label} did not become ready", source="app", level="warning")

    def _load_lmstudio_model(self) -> None:
        model = str(self.settings.get("lmstudio_model") or "gemma-4-e4b")
        try:
            from app.proc import run as proc_run

            proc_run(["lms", "load", model, "-y"], timeout=120, capture_output=True, text=True)
            self.logs.emit(f"Loaded LM Studio model {model}", source="lmstudio")
        except Exception as exc:
            self.logs.emit(f"lms load failed: {exc}", source="lmstudio", level="warning")

    def _engine_ready(self, kind: str) -> bool:
        if kind in {"image", "video", "music", "upscale", "sfx"}:
            return self.comfy.reachable()
        if kind == "voice":
            return bool(self.settings.get("f5_tts_venv") or self.settings.get("voxcpm2_venv") or self.settings.get("qwen3_tts_venv"))
        if kind == "transcribe":
            return bool(self.settings.get("whisper_venv"))
        if kind == "autovideo":
            return self.lmstudio.reachable() and self.comfy.reachable()
        return True

    def _engine_missing_message(self, kind: str) -> str:
        if kind in {"image", "video", "music", "upscale", "sfx"}:
            url = self.settings.get("comfyui_url") or "http://127.0.0.1:8188"
            return f"ComfyUI is not reachable at {url}. Start ComfyUI, then retry. Mock mode is off."
        if kind == "voice":
            return "No voice engine folder is configured. Set the F5-TTS, VoxCPM2 or Qwen3-TTS path in Settings."
        if kind == "transcribe":
            return "No whisper venv is configured. Set the whisper path in Settings."
        if kind == "autovideo":
            return "Topic to Video needs LM Studio and ComfyUI. Start both, then retry."
        return f"Engine for {kind} is not available."

    def _run_mock(self, queue: JobQueue, job: dict[str, Any]) -> list[str]:
        job_id = job["id"]
        kind = job["kind"]
        settings = job.get("settings") or {}
        steps = 8
        for i in range(steps):
            if queue.cancelled(job_id):
                return []
            progress = (i + 1) / steps
            queue.update_progress(job_id, progress, f"{kind} step {i+1}/{steps}")
            self.clock.sleep(0.05 if not self.demo else 0.02)
            time.sleep(0.04)
        outputs: list[str] = []
        if kind in {"image", "upscale"}:
            count = int(settings.get("count") or 1)
            width = int(settings.get("width") or 1024)
            height = int(settings.get("height") or 1024)
            if kind == "upscale":
                width *= int(settings.get("scale") or 2)
                height *= int(settings.get("scale") or 2)
            for i in range(count):
                path = self.output_dir / f"job{job_id}_{i+1}.png"
                write_png(path, min(width, 1280), min(height, 1280), settings.get("prompt") or kind, int(settings.get("seed") or i + 1))
                outputs.append(str(path))
        elif kind == "video":
            path = self.output_dir / f"job{job_id}.mp4"
            write_mp4_placeholder(
                path,
                self.ffmpeg,
                seconds=min(2.0, float(settings.get("length") or 1)),
                width=int(settings.get("width") or 832),
                height=int(settings.get("height") or 480),
            )
            outputs.append(str(path))
        elif kind in {"music", "voice", "sfx"}:
            takes = int(settings.get("takes") or 1)
            length = float(settings.get("length") or 2)
            for i in range(takes):
                path = self.output_dir / f"job{job_id}_take{i+1}.wav"
                write_wav(path, seconds=min(3.0, max(0.4, length / 20.0)), freq=330 + i * 40)
                outputs.append(str(path))
        elif kind == "transcribe":
            path = self.output_dir / f"job{job_id}.txt"
            text = settings.get("expect_text") or "a red cube"
            path.write_text(text + "\n", encoding="utf-8")
            outputs.append(str(path))
        else:
            path = self.output_dir / f"job{job_id}.txt"
            path.write_text("ok\n", encoding="utf-8")
            outputs.append(str(path))
        return outputs

    def _run_real(self, queue: JobQueue, job: dict[str, Any]) -> list[str]:
        kind = job["kind"]
        settings = job.get("settings") or {}
        job_id = job["id"]
        if kind in {"image", "video", "music", "upscale", "sfx"}:
            settings = self._prepare_comfy_inputs(settings)
            workflow = fill_workflow(kind, str(job.get("model") or ""), settings)
            try:
                info = self.comfy.object_info()
            except Exception as exc:
                raise RuntimeError(f"Could not read ComfyUI node list: {exc}") from exc
            problems = check_against_object_info(workflow, info)
            if problems:
                raise RuntimeError(problems[0])
            prompt_id = self.comfy.submit(workflow)
            self.logs.emit(f"submitted ComfyUI prompt {prompt_id}", source="comfy", job_id=job_id)
            saw_ws = {"value": False}

            def on_progress(info: dict[str, Any]) -> None:
                from app.progress import map_comfy_event

                event = info.get("ws")
                if isinstance(event, dict):
                    mapped = map_comfy_event(event, workflow)
                    if mapped:
                        saw_ws["value"] = True
                        progress = mapped.get("progress")
                        current = queue.get(job_id)
                        queue.update_progress(
                            job_id,
                            float(progress if progress is not None else current.get("progress") or 0.05),
                            mapped.get("message"),
                            stage=str(mapped.get("stage") or "sampling"),
                            finishing=bool(mapped.get("finishing")),
                        )
                    return
                if saw_ws["value"]:
                    return
                current = queue.get(job_id)
                elapsed = float(current.get("elapsed_seconds") or 0)
                estimate = float(current.get("estimate_seconds") or 1) or 1.0
                if elapsed >= estimate * 0.9 or float(current.get("progress") or 0) >= 0.88:
                    queue.update_progress(job_id, 0.92, "Finishing: decode and save", stage="finishing", finishing=True)
                else:
                    queue.update_progress(
                        job_id,
                        min(0.88, max(0.05, elapsed / estimate)),
                        "Generating",
                        stage="sampling",
                    )

            history = self.comfy.wait(
                prompt_id,
                timeout=float(settings.get("timeout") or 1800),
                on_progress=on_progress,
                cancel_check=lambda: queue.cancelled(job_id),
            )
            queue.update_progress(job_id, 0.97, "Finishing: decode and save", stage="finishing", finishing=True)
            outputs = self._collect_comfy_outputs(history, job_id)
            if not outputs:
                raise RuntimeError("ComfyUI finished but no output files were found in its output folder.")
            return outputs
        if kind == "voice":
            return self._run_voice(queue, job)
        if kind == "transcribe":
            return self._run_whisper(queue, job)
        raise RuntimeError(f"No real engine handler for job kind {kind}.")

    def comfy_output_dir(self) -> Path:
        root = Path(self.settings.get("comfyui_root") or "")
        nested = root / "ComfyUI" / "output"
        if (root / "ComfyUI").exists():
            return nested
        if root:
            return root / "output"
        return self.output_dir

    def comfy_input_dir(self) -> Path:
        root = Path(self.settings.get("comfyui_root") or "")
        nested = root / "ComfyUI" / "input"
        if (root / "ComfyUI").exists():
            return nested
        return (root / "input") if root else (self.data_dir / "comfy-input")

    def _prepare_comfy_inputs(self, settings: dict[str, Any]) -> dict[str, Any]:
        out = dict(settings)
        src = str(out.get("start_image") or out.get("image") or out.get("path") or "")
        if src and Path(src).is_file():
            dest_dir = self.comfy_input_dir()
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / Path(src).name
            if Path(src).resolve() != dest.resolve():
                import shutil

                shutil.copy2(src, dest)
            out["start_image_name"] = dest.name
        return out

    def _collect_comfy_outputs(self, history: dict[str, Any], job_id: int) -> list[str]:
        import shutil

        outputs: list[str] = []
        raw = history.get("outputs") or {}
        out_root = self.comfy_output_dir()
        for node in raw.values():
            if not isinstance(node, dict):
                continue
            for key in ("images", "gifs", "audio", "videos"):
                for item in node.get(key) or []:
                    filename = item.get("filename")
                    if not filename:
                        continue
                    sub = item.get("subfolder") or ""
                    kind = item.get("type") or "output"
                    base = out_root if kind == "output" else (out_root.parent / kind)
                    src = base / sub / filename if sub else base / filename
                    dest = self.output_dir / f"job{job_id}_{filename}"
                    if src.is_file():
                        shutil.copy2(src, dest)
                        outputs.append(str(dest))
                    elif Path(filename).is_file():
                        outputs.append(str(Path(filename)))
        return outputs

    def _normalize_audio_outputs(self, outputs: list[str], job_id: int, job: dict[str, Any] | None = None) -> list[str]:
        settings = (job or {}).get("settings") or {}
        enabled = settings["normalize_audio"] if "normalize_audio" in settings else self.settings.get("normalize_audio", True)
        if not enabled:
            return outputs
        if not self.ffmpeg.available():
            self.logs.emit("ffmpeg is not available, so loudness normalization was skipped.", source="ffmpeg", job_id=job_id)
            return outputs
        lufs = float(self.settings.get("loudness_lufs") or -14)
        peak = float(self.settings.get("true_peak_dbtp") or -1)
        normalized: list[str] = []
        for item in outputs:
            src = Path(item)
            if src.suffix.lower() not in {".wav", ".flac", ".mp3", ".ogg", ".m4a"}:
                normalized.append(item)
                continue
            dest = src.with_name(src.stem + "_norm" + src.suffix)
            try:
                self.ffmpeg.normalize(src, dest, lufs=lufs, true_peak=peak)
                dest.replace(src)
                self.logs.emit(f"normalized {src.name} to {lufs:.0f} LUFS, true peak {peak:.0f} dBTP", source="ffmpeg", job_id=job_id)
            except Exception as exc:
                self.logs.emit(f"loudness normalization skipped: {exc}", source="ffmpeg", level="warning", job_id=job_id)
            normalized.append(str(src))
        return normalized

    def _run_voice(self, queue: JobQueue, job: dict[str, Any]) -> list[str]:
        settings = job.get("settings") or {}
        engine = str(settings.get("engine") or settings.get("model") or "f5-tts")
        engine_dir = engine_dir_for(self.settings, engine)
        ref_wav, ref_txt = resolve_voice_ref(self.settings, str(settings.get("voice_ref") or settings.get("ref") or ""))
        if not ref_wav.is_file() or not ref_txt.is_file():
            raise VoiceError(f"Voice reference is missing: {ref_wav} / {ref_txt}")
        script = self.output_dir / f"job{job['id']}_script.txt"
        script.write_text(str(settings.get("text") or settings.get("prompt") or ""), encoding="utf-8")
        out = self.output_dir / f"job{job['id']}.wav"
        cmd = build_clone_command(
            engine_dir,
            ref_wav,
            ref_txt,
            script,
            out,
            seed=int(settings.get("seed") or 42) if int(settings.get("seed") or -1) >= 0 else 42,
            speed=float(settings.get("speed") or 1.0),
        )

        def on_line(line: str) -> None:
            self.logs.ingest_raw(line, default_source="tts", job_id=job["id"])
            progress = parse_progress(line)
            if progress is not None:
                queue.update_progress(job["id"], progress)

        run_clone(engine_dir, cmd, on_line=on_line)
        if not out.is_file():
            raise VoiceError(f"Voice engine did not write {out}")
        return [str(out)]

    def _run_whisper(self, queue: JobQueue, job: dict[str, Any]) -> list[str]:
        import subprocess

        settings = job.get("settings") or {}
        venv = str(self.settings.get("whisper_venv") or "")
        src = str(settings.get("path") or settings.get("audio") or "")
        if not src or not Path(src).is_file():
            raise RuntimeError("Transcription needs an audio file path.")
        out = self.output_dir / f"job{job['id']}.txt"
        from app.paths import transcribe_script_path

        script = transcribe_script_path(str(self.settings.get("whisper_script") or "") or None)
        if not script.is_file():
            raise RuntimeError(f"Whisper script was not found at {script}.")
        python = venv_python(venv)
        model_name = str(settings.get("model") or settings.get("whisper_model") or self.settings.get("whisper_model") or "small")
        cmd = [str(python), str(script), "--audio", src, "--out", str(out), "--model", model_name]
        language = str(settings.get("language") or "").strip()
        if language:
            cmd += ["--language", language]
        from app.proc import popen

        proc = popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert proc.stdout is not None
        from app.proc import iter_process_lines, normalize_progress_line

        for line in iter_process_lines(proc.stdout):
            cleaned = normalize_progress_line(line)
            if cleaned:
                self.logs.ingest_raw(cleaned, default_source="whisper", job_id=job["id"])
            progress = parse_progress(line)
            if progress is not None:
                queue.update_progress(job["id"], progress)
        proc.wait()
        if proc.returncode != 0 or not out.is_file():
            raise RuntimeError("Whisper transcription failed.")
        return [str(out)]

    def start_comfyui(self) -> dict[str, Any]:
        if self.comfy.reachable():
            return {"ok": True, "already_running": True}
        root = Path(self.settings.get("comfyui_root") or "")
        bat = root / "Start-ComfyUI.bat"
        if not bat.is_file():
            nested = root / "ComfyUI" / "Start-ComfyUI.bat"
            bat = nested if nested.is_file() else bat
        if not bat.is_file():
            raise RuntimeError(f"Start-ComfyUI.bat was not found under {root or '(ComfyUI folder not set)'}.")
        proc_popen(["cmd", "/c", str(bat)], cwd=str(bat.parent))
        self.logs.emit("Starting ComfyUI", source="comfy")
        return {"ok": True, "started": str(bat)}

    def list_voice_refs(self) -> list[dict[str, Any]]:
        root = Path(self.settings.get("f5_tts_venv") or "")
        ref = root / "ref"
        options = [
            {"id": "current", "label": "Newer voice reference (Dec 2)", "wav": str(ref / "ref_main.wav"), "txt": str(ref / "corey_ref_seg.txt")},
            {"id": "previous", "label": "Original voice (Nov 27)", "wav": str(ref / "backup_20261202" / "ref_main.wav"), "txt": str(ref / "backup_20261202" / "corey_ref_seg.txt")},
        ]
        for item in options:
            item["available"] = Path(item["wav"]).is_file() and Path(item["txt"]).is_file()
        return options

    def _record_asset(self, job: dict[str, Any], path: str) -> None:
        settings = job.get("settings") or {}
        kind = job["kind"] if job["kind"] != "sfx" else "audio"
        if kind == "transcribe":
            kind = "text"
        self.db.execute(
            """INSERT INTO assets(project_id, job_id, kind, path, prompt, model, seed, settings, created_at, tags)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job.get("project_id"),
                job["id"],
                kind,
                path,
                settings.get("prompt") or settings.get("description") or settings.get("text"),
                job.get("model"),
                settings.get("seed"),
                json.dumps(settings),
                self.clock.time(),
                json.dumps([]),
            ),
        )

    def list_projects(self) -> list[dict[str, Any]]:
        projects = self.db.query("SELECT * FROM projects ORDER BY updated_at DESC")
        for project in projects:
            assets = self.db.query("SELECT * FROM assets WHERE project_id = ? ORDER BY id DESC", (project["id"],))
            project["assets"] = assets
            project["asset_count"] = len(assets)
        return projects

    def create_project(self, name: str, kind: str = "mixed") -> dict[str, Any]:
        now = self.clock.time()
        cur = self.db.execute(
            "INSERT INTO projects(name, kind, created_at, updated_at, settings) VALUES (?, ?, ?, ?, ?)",
            (name, kind, now, now, "{}"),
        )
        return self.db.query_one("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)) or {}

    def list_assets(self, kind: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT * FROM assets ORDER BY id DESC")
        if kind and kind != "all":
            rows = [r for r in rows if r["kind"] == kind]
        if search:
            needle = search.lower()
            rows = [
                r
                for r in rows
                if needle in (r.get("prompt") or "").lower()
                or needle in (r.get("model") or "").lower()
                or needle in (r.get("path") or "").lower()
            ]
        from app.viewer import media_kind

        projects = {row["id"]: row["name"] for row in self.db.query("SELECT id, name FROM projects")}
        for row in rows:
            row["media_kind"] = media_kind(row.get("path") or "", str(row.get("kind") or "file"))
            kind = str(row.get("kind") or "")
            model = str(row.get("model") or "")
            if kind.startswith("autovideo") or model in {"kenburns", "Auto Video"}:
                row["label"] = projects.get(row.get("project_id")) or row.get("prompt") or "Auto Video"
                row["model"] = "Auto Video"
            else:
                row["label"] = row.get("prompt") or Path(row.get("path") or "").name
        return rows

    def registered_asset_paths(self) -> set[str]:
        rows = self.db.query("SELECT path FROM assets")
        return {str(row["path"]) for row in rows if row.get("path")}

    def resolve_asset_path(self, path: str) -> Path:
        from app.viewer import resolve_registered

        return resolve_registered(path, self.registered_asset_paths())

    def thumbnail_for(self, path: str) -> Path:
        from app.viewer import ensure_thumbnail

        source = self.resolve_asset_path(path)
        return ensure_thumbnail(source, self.data_dir / "thumbs", self.ffmpeg)

    def open_asset(self, path: str, mode: str = "open") -> dict[str, Any]:
        from app.viewer import open_with_default, show_in_folder

        resolved = self.resolve_asset_path(path)
        if mode == "folder":
            show_in_folder(resolved)
        else:
            open_with_default(resolved)
        return {"ok": True, "path": str(resolved), "mode": mode}

    def delete_asset(self, asset_id: int) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM assets WHERE id = ?", (asset_id,))
        if not row:
            raise RuntimeError("Asset not found")
        self.db.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        path = Path(row["path"])
        still_used = self.db.query_one("SELECT id FROM assets WHERE path = ?", (str(path),))
        if path.is_file() and not still_used:
            path.unlink()
        return {"ok": True, "id": asset_id}

    def assistant(self, task: str, text: str, model: str | None = None) -> dict[str, Any]:
        model = model or self.settings.get("lmstudio_model") or "gemma-4-e4b"
        system = {
            "prompt": "Write a concise image prompt.",
            "lyrics": "Write song lyrics with [verse] and [chorus] tags.",
            "script": "Write a short video script.",
            "negative": "Suggest a negative prompt.",
        }.get(task, "Help with this creative task.")
        if self.mock or not self.lmstudio.reachable():
            suggestion = self._mock_assistant(task, text)
            self.logs.emit("assistant used mock/local helper", source="lmstudio")
            return {"text": suggestion, "model": model, "mock": True}
        self.arbiter.prepare("lmstudio", "llm")
        try:
            try:
                result = self.lmstudio.complete(text, model=model, system=system)
            except Exception:
                self._load_lmstudio_model()
                result = self.lmstudio.complete(text, model=model, system=system)
            return {"text": result, "model": model, "mock": False}
        finally:
            self.arbiter.release("llm", keep_warm=False)

    def _mock_assistant(self, task: str, text: str) -> str:
        text = text.strip() or "a quiet studio scene"
        if task == "lyrics":
            return f"[verse]\n{text}\nlights low and the night is wide\n[chorus]\nkeep the lumen burning"
        if task == "negative":
            return "blurry, extra fingers, watermark, text, low quality"
        if task == "script":
            return f"Scene 1: {text}. Scene 2: the camera drifts closer. Scene 3: title card."
        return f"{text}, cinematic lighting, detailed, natural color, sharp focus"

    def gpu_stats(self) -> dict[str, Any]:
        return self.gpu.sample().to_dict()
