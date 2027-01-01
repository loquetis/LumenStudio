"""Topic to Video pipeline with resumable stages and parent/child jobs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable

from app.autovideo.assembly import (
    concat_command,
    concat_list,
    fit_clip_command,
    frame_size,
    ken_burns_command,
    metadata_files,
    mix_command,
    mux_command,
    pad_audio_command,
)
from app.autovideo.script import fallback_plan, generate_plan
from app.autovideo.timing import captions_for_scenes, fit_to_target, scene_durations, total_duration, write_srt
from app.media import write_png, write_wav

STAGES = ["script", "scenes", "voice", "music", "captions", "assemble"]


class AutoVideoPipeline:
    def __init__(self, studio: Any) -> None:
        self.studio = studio

    def project_dir(self, job: dict[str, Any]) -> Path:
        settings = job.get("settings") or {}
        raw = settings.get("project_dir")
        if raw:
            path = Path(raw)
        else:
            root = Path(self.studio.settings.get("projects_dir") or (self.studio.data_dir / "projects"))
            path = root / f"autovideo-{job['id']}"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def state_path(self, job: dict[str, Any]) -> Path:
        return self.project_dir(job) / "state.json"

    def load_state(self, job: dict[str, Any]) -> dict[str, Any]:
        path = self.state_path(job)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        return {"done": [], "assets": {}, "plan": None}

    def save_state(self, job: dict[str, Any], state: dict[str, Any]) -> None:
        self.state_path(job).write_text(json.dumps(state, indent=2), encoding="utf-8")

    def step_estimates(self, settings: dict[str, Any]) -> dict[str, float]:
        scenes = max(1, int(settings.get("scene_count") or 4))
        video_model = str(settings.get("video_model") or "kenburns")
        # Measured on CUBE-ALIEN: script 45s, 4 Klein stills 79s, F5 114s, ACE-Step 30s, whisper 6s, ffmpeg 16s.
        scene_each = 19.75 if video_model == "kenburns" else 180.0
        voice_each = 28.5
        return {
            "script": 45.0,
            "scenes": scene_each * scenes,
            "voice": voice_each * scenes,
            "music": 30.0 if settings.get("music", True) else 0.0,
            "captions": 6.0 if settings.get("captions", True) else 0.0,
            "assemble": 16.0,
        }

    def estimate_seconds(self, settings: dict[str, Any]) -> float:
        return float(sum(self.step_estimates(settings).values()))

    def run(self, queue: Any, job: dict[str, Any]) -> list[str]:
        settings = dict(job.get("settings") or {})
        state = self.load_state(job)
        children = self._ensure_children(queue, job)
        automatic = bool(settings.get("fully_automatic"))
        outputs: list[str] = []
        for index, stage in enumerate(STAGES):
            if queue.cancelled(job["id"]):
                return []
            child_id = children[stage]
            if stage in state.get("done", []) and self._stage_outputs_exist(job, state, stage):
                queue.complete(child_id, state.get("assets", {}).get(stage) or [])
                continue
            self._start_child(queue, child_id, stage)
            queue.update_progress(job["id"], index / len(STAGES), f"Auto video: {stage}")
            try:
                stage_outputs = self._run_stage(queue, job, state, stage)
            except Exception as exc:
                queue.fail(child_id, str(exc))
                raise
            state.setdefault("done", [])
            if stage not in state["done"]:
                state["done"].append(stage)
            state.setdefault("assets", {})[stage] = stage_outputs
            self.save_state(job, state)
            self._register_outputs(job, stage_outputs, stage)
            queue.complete(child_id, stage_outputs)
            if stage == "script" and not automatic and not settings.get("approved"):
                job["status"] = "review"
                job["settings"] = {**settings, "project_dir": str(self.project_dir(job)), "plan": state.get("plan")}
                queue._persist(job)
                self.studio.logs.emit("Script ready for review", source="app", job_id=job["id"])
                return []
        final = self.project_dir(job) / "video.mp4"
        if final.is_file():
            outputs.append(str(final))
        thumb = self.project_dir(job) / "thumb.png"
        if thumb.is_file():
            outputs.append(str(thumb))
        for name in ("title.txt", "description.txt", "tags.txt", "script.txt", "captions.srt"):
            meta = self.project_dir(job) / name
            if meta.is_file():
                outputs.append(str(meta))
        return outputs

    def approve(self, job_id: int, plan: dict[str, Any] | None = None) -> dict[str, Any]:
        job = self.studio.queue.get(job_id)
        state = self.load_state(job)
        if plan:
            from app.autovideo.script import validate_plan

            state["plan"] = validate_plan(plan, job.get("settings") or {})
            (self.project_dir(job) / "plan.json").write_text(json.dumps(state["plan"], indent=2), encoding="utf-8")
        settings = dict(job.get("settings") or {})
        settings["approved"] = True
        settings["project_dir"] = str(self.project_dir(job))
        job["settings"] = settings
        job["status"] = "queued"
        job["progress"] = 0.15
        self.studio.queue._persist(job)
        self.save_state(job, state)
        return self.studio.queue.get(job_id)

    def retry_failed(self, job_id: int) -> dict[str, Any]:
        job = self.studio.queue.get(job_id)
        job["status"] = "queued"
        job["error"] = None
        settings = dict(job.get("settings") or {})
        settings["approved"] = True
        job["settings"] = settings
        self.studio.queue._persist(job)
        self.studio.queue.requeue_blocked_children(job_id)
        return self.studio.queue.get(job_id)

    def _ensure_children(self, queue: Any, job: dict[str, Any]) -> dict[str, int]:
        existing = {
            child["settings"].get("stage"): child["id"]
            for child in queue.list_jobs()
            if child.get("parent_id") == job["id"]
        }
        children = {}
        for stage in STAGES:
            if stage in existing:
                children[stage] = existing[stage]
                continue
            children[stage] = queue.add(
                {
                    "kind": f"autovideo-{stage}",
                    "title": f"{job['title']} · {stage}",
                    "model": job.get("model"),
                    "settings": {"stage": stage, "parent": job["id"]},
                    "parent_id": job["id"],
                    "gpu": False,
                    "project_id": job.get("project_id"),
                    "estimate_seconds": max(1.0, self.step_estimates(job.get("settings") or {}).get(stage, 8.0)),
                }
            )
        return children

    def _start_child(self, queue: Any, child_id: int, stage: str) -> None:
        child = queue._jobs[child_id]
        if child["status"] == "done":
            child["status"] = "queued"
        child["status"] = "running"
        child["started_at"] = queue.clock.time()
        child["progress"] = 0.05
        child["elapsed_seconds"] = 0.0
        from app.timers import JobTimer

        timer = JobTimer(job_id=str(child_id), clock=queue.clock)
        timer.start()
        queue._timers[child_id] = timer
        queue._persist(child)
        self.studio.logs.emit(f"child step {stage} started", source="app", job_id=child_id)

    def _register_outputs(self, job: dict[str, Any], paths: list[str], stage: str) -> None:
        plan = self.load_state(job).get("plan") or {}
        label = str(plan.get("title") or (job.get("settings") or {}).get("topic") or "Auto Video")
        for path in paths:
            existing = self.studio.db.query_one("SELECT id FROM assets WHERE path = ?", (path,))
            if existing:
                continue
            record = dict(job)
            record["kind"] = "autovideo"
            record["model"] = "Auto Video"
            settings = dict(job.get("settings") or {})
            settings["prompt"] = label
            settings["stage"] = stage
            record["settings"] = settings
            self.studio._record_asset(record, path)

    def _stage_outputs_exist(self, job: dict[str, Any], state: dict[str, Any], stage: str) -> bool:
        root = self.project_dir(job)
        if stage == "script":
            return (root / "plan.json").is_file()
        if stage == "assemble":
            return (root / "video.mp4").is_file()
        assets = (state.get("assets") or {}).get(stage) or []
        return bool(assets) and all(Path(path).is_file() for path in assets)

    def _run_stage(self, queue: Any, job: dict[str, Any], state: dict[str, Any], stage: str) -> list[str]:
        handler: dict[str, Callable[..., list[str]]] = {
            "script": self._stage_script,
            "scenes": self._stage_scenes,
            "voice": self._stage_voice,
            "music": self._stage_music,
            "captions": self._stage_captions,
            "assemble": self._stage_assemble,
        }
        return handler[stage](queue, job, state)

    def _stage_script(self, queue: Any, job: dict[str, Any], state: dict[str, Any]) -> list[str]:
        settings = job.get("settings") or {}
        root = self.project_dir(job)
        if self.studio.mock:
            plan = fallback_plan(settings)
        else:
            if not self.studio.lmstudio.reachable():
                raise RuntimeError("LM Studio is not reachable at the configured URL.")
            model = str(settings.get("llm_model") or self.studio.settings.get("lmstudio_model") or "gemma-4-e4b")

            def complete(prompt: str) -> str:
                return self.studio.lmstudio.complete(prompt, model=model, system="You write structured video plans as JSON.")

            plan = generate_plan(complete, settings, retries=3)
            self.studio.lmstudio.unload(model)
        state["plan"] = plan
        path = root / "plan.json"
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        for name, content in metadata_files(plan).items():
            (root / name).write_text(content, encoding="utf-8")
        queue.update_progress(job["id"], 0.16, "Script ready")
        return [str(path)]

    def _stage_scenes(self, queue: Any, job: dict[str, Any], state: dict[str, Any]) -> list[str]:
        settings = job.get("settings") or {}
        plan = state.get("plan") or json.loads((self.project_dir(job) / "plan.json").read_text(encoding="utf-8"))
        root = self.project_dir(job) / "scenes"
        root.mkdir(parents=True, exist_ok=True)
        width, height = frame_size(str(settings.get("aspect") or "16:9"), str(settings.get("resolution") or "720p"))
        outputs = []
        sections = plan["sections"]
        for index, section in enumerate(sections, 1):
            if queue.cancelled(job["id"]):
                raise RuntimeError("cancelled")
            dest = root / f"{section['id']}.png"
            if not dest.is_file():
                if self.studio.mock:
                    write_png(dest, min(width, 640), min(height, 640), section.get("visual_prompt") or section["id"], index)
                else:
                    self._render_scene_still(section, dest, settings, width, height)
            outputs.append(str(dest))
            queue.update_progress(job["id"], 0.16 + 0.28 * (index / len(sections)), f"Scene {index}/{len(sections)}")
        return outputs

    def _render_scene_still(self, section: dict[str, Any], dest: Path, settings: dict[str, Any], width: int, height: int) -> None:
        from app.workflows import check_against_object_info, fill_workflow

        if not self.studio.comfy.reachable():
            raise RuntimeError("ComfyUI is not reachable. Start ComfyUI, then retry.")
        workflow = fill_workflow(
            "image",
            str(settings.get("image_model") or "flux2-klein"),
            {
                "prompt": section.get("visual_prompt"),
                "width": width,
                "height": height,
                "steps": 4,
                "seed": int(settings.get("seed") or 1),
                "count": 1,
            },
        )
        problems = check_against_object_info(workflow, self.studio.comfy.object_info())
        if problems:
            raise RuntimeError(problems[0])
        prompt_id = self.studio.comfy.submit(workflow)
        history = self.studio.comfy.wait(prompt_id, timeout=600)
        copied = self.studio._collect_comfy_outputs(history, int(settings.get("job_id") or 0) or 0)
        if not copied:
            raise RuntimeError(f"ComfyUI produced no image for {section.get('id')}")
        shutil.copy2(copied[0], dest)

    def _stage_voice(self, queue: Any, job: dict[str, Any], state: dict[str, Any]) -> list[str]:
        plan = state["plan"]
        root = self.project_dir(job)
        outputs = []
        measured: dict[str, float] = {}
        for section in plan["sections"]:
            dest = root / "voice" / f"{section['id']}.wav"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.is_file():
                if self.studio.mock:
                    write_wav(dest, seconds=max(0.6, float(section.get("duration") or 2) / 4.0))
                else:
                    self._speak(section, dest, job)
            outputs.append(str(dest))
            try:
                measured[section["id"]] = self.studio.ffmpeg.duration(dest)
            except Exception:
                measured[section["id"]] = float(section.get("duration") or 2)
        state["measured"] = measured
        narration = root / "narration.wav"
        self._concat_audio([Path(path) for path in outputs], narration)
        outputs.append(str(narration))
        return outputs

    def _speak(self, section: dict[str, Any], dest: Path, job: dict[str, Any]) -> None:
        settings = job.get("settings") or {}
        fake_job = {
            "id": job["id"],
            "settings": {
                "engine": settings.get("voice_engine") or "f5-tts",
                "model": settings.get("voice_engine") or "f5-tts",
                "text": section.get("text"),
                "voice_ref": settings.get("voice_ref") or "current",
                "seed": settings.get("seed") or 42,
            },
        }
        produced = self.studio._run_voice(self.studio.queue, fake_job)
        shutil.copy2(produced[0], dest)

    def _stage_music(self, queue: Any, job: dict[str, Any], state: dict[str, Any]) -> list[str]:
        settings = job.get("settings") or {}
        if not settings.get("music", True):
            return []
        dest = self.project_dir(job) / "music.wav"
        if dest.is_file():
            return [str(dest)]
        plan = state["plan"]
        length = total_duration(plan["sections"], state.get("measured"))
        if self.studio.mock:
            write_wav(dest, seconds=max(1.0, min(4.0, length)), freq=196)
            return [str(dest)]
        fake = {
            "id": job["id"],
            "kind": "music",
            "model": "ace-step-1.5-turbo",
            "settings": {
                "model": "ace-step-1.5-turbo",
                "description": settings.get("music_style") or plan.get("music_prompt"),
                "length": max(8, int(length)),
                "takes": 1,
                "seed": settings.get("seed") or 1,
            },
        }
        produced = self.studio._run_real(self.studio.queue, fake)
        src = Path(produced[0])
        if src.suffix.lower() in {".wav", ".mp3", ".flac", ".ogg", ".m4a"}:
            shutil.copy2(src, dest)
        else:
            self.studio.ffmpeg.write_silence_wav(dest, seconds=max(2.0, min(8.0, length)))
        return [str(dest)]

    def _stage_captions(self, queue: Any, job: dict[str, Any], state: dict[str, Any]) -> list[str]:
        settings = job.get("settings") or {}
        if not settings.get("captions", True):
            return []
        root = self.project_dir(job)
        narration = root / "narration.wav"
        plan = state["plan"]
        duration = total_duration(plan["sections"], state.get("measured"))
        text = plan.get("narration") or ""
        if not self.studio.mock and narration.is_file() and self.studio.settings.get("whisper_venv"):
            fake = {"id": job["id"], "settings": {"path": str(narration)}}
            try:
                transcript = self.studio._run_whisper(self.studio.queue, fake)
                text = Path(transcript[0]).read_text(encoding="utf-8").strip() or text
            except Exception as exc:
                self.studio.logs.emit(f"whisper captions fell back to the script: {exc}", source="whisper", job_id=job["id"])
        target = float(settings.get("length_seconds") or duration or 30)
        spoken = scene_durations(plan["sections"], state.get("measured"))
        fitted = fit_to_target(spoken, target)
        state["fitted"] = fitted
        cues = captions_for_scenes(plan["sections"], fitted)
        srt = root / "captions.srt"
        srt.write_text(write_srt(cues), encoding="utf-8")
        (root / "words.json").write_text(json.dumps({"transcript": text, "cues": cues}, indent=2), encoding="utf-8")
        return [str(srt)]

    def _stage_assemble(self, queue: Any, job: dict[str, Any], state: dict[str, Any]) -> list[str]:
        settings = job.get("settings") or {}
        root = self.project_dir(job)
        plan = state["plan"]
        width, height = frame_size(str(settings.get("aspect") or "16:9"), str(settings.get("resolution") or "720p"))
        target = float(settings.get("length_seconds") or 30)
        spoken = scene_durations(plan["sections"], state.get("measured"))
        durations = state.get("fitted") or fit_to_target(spoken, target)
        state["fitted"] = durations
        shots = root / "shots"
        shots.mkdir(parents=True, exist_ok=True)
        shot_paths = []
        for section, duration in zip(plan["sections"], durations):
            still = root / "scenes" / f"{section['id']}.png"
            clip = root / "scenes" / f"{section['id']}.mp4"
            shot = shots / f"{section['id']}.mp4"
            if clip.is_file():
                self.studio.ffmpeg.run(fit_clip_command(clip, shot, duration, width, height))
            else:
                self.studio.ffmpeg.run(ken_burns_command(still, shot, duration, width, height))
            shot_paths.append(shot)
        listing = root / "shots.txt"
        listing.write_text(concat_list(shot_paths), encoding="utf-8")
        silent = root / "video_silent.mp4"
        self.studio.ffmpeg.run(concat_command(listing, silent))
        music = root / "music.wav"
        mixed = root / "final_audio.wav"
        self.studio.ffmpeg.run(
            mix_command(
                root / "narration.wav",
                music if music.is_file() else None,
                mixed,
                lufs=float(self.studio.settings.get("loudness_lufs") or -14),
                true_peak=float(self.studio.settings.get("true_peak_dbtp") or -1),
            )
        )
        fitted_total = round(sum(durations), 3)
        padded = root / "final_audio_padded.wav"
        self.studio.ffmpeg.run(pad_audio_command(mixed, padded, fitted_total))
        final = root / "video.mp4"
        captions = root / "captions.srt"
        burn = captions if settings.get("captions", True) and captions.is_file() else None
        try:
            self.studio.ffmpeg.run(
                mux_command(
                    silent,
                    padded,
                    final,
                    burn,
                    height=height,
                    caption_size=int(settings.get("caption_size") or 0) or None,
                    caption_box=bool(settings.get("caption_box")),
                    duration=fitted_total,
                )
            )
        except Exception:
            self.studio.ffmpeg.run(mux_command(silent, padded, final, None, duration=fitted_total))
        thumb = root / "thumb.png"
        first = root / "scenes" / f"{plan['sections'][0]['id']}.png"
        if first.is_file():
            shutil.copy2(first, thumb)
        else:
            write_png(thumb, 1280, 720, plan.get("title") or "Auto video", 1)
        for name, content in metadata_files(plan).items():
            (root / name).write_text(content, encoding="utf-8")
        queue.update_progress(job["id"], 0.98, "Assembled video", stage="finishing", finishing=True)
        return [str(final), str(thumb)]

    def _concat_audio(self, paths: list[Path], dest: Path) -> None:
        listing = dest.with_suffix(".txt")
        listing.write_text(concat_list(paths), encoding="utf-8")
        self.studio.ffmpeg.run(concat_command(listing, dest, audio=True))
