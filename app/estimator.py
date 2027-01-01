"""ETA estimator: design priors, then a weighted average of recent runs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.db import Database
from app.timers import format_hms


# Starting estimates. Image, voice, whisper and ACE-Step priors are seeded from
# the 1.0.2 CUBE-ALIEN measurements (Klein 768 / 19.2 s, Z-Image 768x8 / 33.7 s,
# F5-TTS 51.2 s, whisper small 7.3 s, ACE-Step 25 s clip / 29.9 s).
PRIORS: dict[str, dict[str, Any]] = {
    "z-image-turbo": {"kind": "image", "seconds": 26.4, "load": 4.0, "unit": "still"},
    "flux2-klein": {"kind": "image", "seconds": 23.47, "load": 6.0, "unit": "still"},
    "flux.2-klein": {"kind": "image", "seconds": 23.47, "load": 6.0, "unit": "still"},
    "juggernaut-xi": {"kind": "image", "seconds": 12.0, "load": 5.0, "unit": "still"},
    "pony-realism": {"kind": "image", "seconds": 12.0, "load": 5.0, "unit": "still"},
    "flux1-dev-gguf": {"kind": "image", "seconds": 30.0, "load": 10.0, "unit": "still"},
    "realesrgan-x4plus": {"kind": "upscale", "seconds": 4.0, "load": 2.0, "unit": "image"},
    "wan-2.2-ti2v-5b": {"kind": "video", "seconds": 360.0, "load": 40.0, "unit": "clip"},
    "wan22": {"kind": "video", "seconds": 360.0, "load": 40.0, "unit": "clip"},
    "ltx-video-2b": {"kind": "video", "seconds": 210.0, "load": 30.0, "unit": "clip"},
    "ltx-2.5": {"kind": "video", "seconds": 1140.0, "load": 240.0, "unit": "clip"},
    "framepack": {"kind": "video", "seconds_per_video_second": 180.0, "load": 40.0, "unit": "second"},
    "ace-step-1.5-turbo": {"kind": "music", "seconds": 33.36, "load": 16.0, "unit": "take"},
    "stable-audio-open": {"kind": "music", "seconds": 20.0, "load": 15.0, "unit": "take"},
    "f5-tts": {"kind": "voice", "seconds": 51.2, "realtime": 2.0, "load": 46.0, "unit": "audio"},
    "voxcpm2": {"kind": "voice", "realtime": 0.38, "load": 75.0, "unit": "audio"},
    "qwen3-tts": {"kind": "voice", "realtime": 0.25, "load": 75.0, "unit": "audio"},
    "whisper-small": {"kind": "transcribe", "seconds": 7.3, "realtime": 12.0, "load": 2.3, "unit": "audio"},
    "whisper-large-v3-turbo": {"kind": "transcribe", "realtime": 4.0, "load": 12.0, "unit": "audio"},
}

MODEL_ALIASES = {
    "klein": "flux2-klein",
    "flux2-klein-4b": "flux2-klein",
    "flux.2 klein": "flux2-klein",
    "z-image": "z-image-turbo",
    "zimage": "z-image-turbo",
    "juggernaut": "juggernaut-xi",
    "pony": "pony-realism",
    "flux1": "flux1-dev-gguf",
    "flux.1": "flux1-dev-gguf",
    "wan": "wan-2.2-ti2v-5b",
    "wan22": "wan-2.2-ti2v-5b",
    "wan 2.2": "wan-2.2-ti2v-5b",
    "ltx2b": "ltx-video-2b",
    "ltx-2b": "ltx-video-2b",
    "ltx25": "ltx-2.5",
    "ltx-2.5-22b": "ltx-2.5",
    "ace-step": "ace-step-1.5-turbo",
    "ace": "ace-step-1.5-turbo",
    "stable-audio": "stable-audio-open",
    "f5": "f5-tts",
    "voxcpm": "voxcpm2",
    "qwen3": "qwen3-tts",
}


def normalize_model(model: str | None) -> str:
    raw = (model or "").strip().lower()
    if raw in PRIORS:
        return raw
    if raw in MODEL_ALIASES:
        return MODEL_ALIASES[raw]
    for alias, canonical in MODEL_ALIASES.items():
        if alias in raw:
            return canonical
    for key in PRIORS:
        if key in raw:
            return key
    return raw or "unknown"


@dataclass
class Estimate:
    seconds: float
    confidence: str
    runs: int
    label: str
    load_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "seconds": self.seconds,
            "confidence": self.confidence,
            "runs": self.runs,
            "label": self.label,
            "load_seconds": self.load_seconds,
            "hms": format_hms(self.seconds),
        }


class Estimator:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db
        self._memory: list[dict[str, Any]] = []

    def _history(self, kind: str, model: str) -> list[dict[str, Any]]:
        model = normalize_model(model)
        rows: list[dict[str, Any]] = []
        if self.db is not None:
            rows = self.db.query(
                "SELECT kind, model, settings, seconds FROM timing_records WHERE kind = ? ORDER BY id DESC LIMIT 40",
                (kind,),
            )
            rows = [r for r in rows if normalize_model(r["model"]) == model]
        mem = [r for r in self._memory if r["kind"] == kind and normalize_model(r["model"]) == model]
        return mem + rows

    def _prior_seconds(self, kind: str, model: str, settings: dict[str, Any]) -> tuple[float, float]:
        key = normalize_model(model)
        prior = PRIORS.get(key, {})
        load = float(prior.get("load") or 5.0)
        count = max(1, int(settings.get("count") or settings.get("takes") or 1))
        width = int(settings.get("width") or 1024)
        height = int(settings.get("height") or 1024)
        steps = int(settings.get("steps") or 4)
        frames = int(settings.get("frames") or 49)
        length = float(settings.get("length") or settings.get("seconds") or 0)

        if key == "framepack" or "framepack" in key:
            video_seconds = length or max(1.0, frames / float(settings.get("fps") or 30))
            work = float(prior.get("seconds_per_video_second") or 180.0) * video_seconds
            return load + work, load

        if "realtime" in prior:
            if not length and prior.get("seconds"):
                return float(prior["seconds"]) * count, load
            audio = length or 60.0
            gen = audio / float(prior["realtime"])
            return load + gen * count, load

        base = float(prior.get("seconds") or self._fallback(kind))
        if kind == "image":
            pixels = max(1, width * height)
            scale = (pixels / (1024 * 1024)) * (steps / max(1, 4 if "klein" in key or "z-image" in key else steps))
            if "klein" in key or "z-image" in key:
                scale = (pixels / (1024 * 1024)) * (steps / 4.0)
            elif "flux1" in key:
                scale = (pixels / (1024 * 1024)) * (steps / 20.0)
            else:
                scale = (pixels / (1024 * 1024)) * (steps / 20.0)
            work = base * max(0.25, scale) * count
            return load + work, load
        if kind == "video":
            scale = (frames / 49.0) * (steps / 20.0) * ((width * height) / (832 * 480))
            work = max(30.0, (base - load) * max(0.3, scale))
            return load + work, load
        if kind in {"music", "sfx"}:
            audio = length or 60.0
            work = base * (audio / 60.0) * count
            return load + work, load
        return load + base * count, load

    def _fallback(self, kind: str) -> float:
        return {
            "image": 14.0,
            "video": 360.0,
            "music": 30.0,
            "voice": 65.0,
            "upscale": 4.0,
            "transcribe": 12.0,
            "ffmpeg": 5.0,
        }.get(kind, 20.0)

    def estimate(self, kind: str, model: str = "", **settings: Any) -> Estimate:
        history = self._history(kind, model)
        similar = self._similar(history, settings)
        prior_seconds, load = self._prior_seconds(kind, model, settings)
        if similar:
            weights = []
            values = []
            for i, row in enumerate(similar[:12]):
                w = 1.0 / (1.0 + i * 0.15)
                weights.append(w)
                values.append(float(row["seconds"]))
            measured = sum(v * w for v, w in zip(values, weights)) / sum(weights)
            seconds = max(0.5, measured)
            runs = len(similar)
            confidence = "measured" if runs >= 3 else "learning"
            label = f"about {format_hms(seconds)} (based on {runs} run{'s' if runs != 1 else ''})"
            return Estimate(seconds=seconds, confidence=confidence, runs=runs, label=label, load_seconds=load)
        seconds = max(0.5, prior_seconds)
        label = f"rough estimate {format_hms(seconds)} (no runs yet)"
        return Estimate(seconds=seconds, confidence="rough", runs=0, label=label, load_seconds=load)

    def _similar(self, history: list[dict[str, Any]], settings: dict[str, Any]) -> list[dict[str, Any]]:
        if not history:
            return []
        target_w = int(settings.get("width") or 0)
        target_h = int(settings.get("height") or 0)
        target_steps = int(settings.get("steps") or 0)
        out = []
        for row in history:
            try:
                stored = json.loads(row["settings"]) if isinstance(row["settings"], str) else (row["settings"] or {})
            except json.JSONDecodeError:
                stored = {}
            if target_w and stored.get("width") and abs(int(stored["width"]) - target_w) > 256:
                continue
            if target_h and stored.get("height") and abs(int(stored["height"]) - target_h) > 256:
                continue
            if target_steps and stored.get("steps") and abs(int(stored["steps"]) - target_steps) > 8:
                continue
            out.append(row)
        return out or history

    def record(
        self,
        kind: str,
        model: str,
        settings: dict[str, Any] | None = None,
        seconds: float = 0.0,
        load_seconds: float = 0.0,
        job_id: int | None = None,
        status: str = "done",
        created_at: float | None = None,
    ) -> None:
        if status in {"failed", "cancelled", "error"}:
            return
        if seconds <= 0:
            return
        payload = {
            "kind": kind,
            "model": model,
            "settings": settings or {},
            "seconds": float(seconds),
        }
        self._memory.insert(0, payload)
        if self.db is not None:
            import time

            self.db.execute(
                "INSERT INTO timing_records(kind, model, settings, seconds, load_seconds, created_at, job_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    kind,
                    model,
                    json.dumps(settings or {}),
                    float(seconds),
                    float(load_seconds),
                    float(created_at if created_at is not None else time.time()),
                    job_id,
                ),
            )

    def remaining(self, estimate_seconds: float, elapsed: float, progress: float) -> float:
        """Never return negative or zero time left while a job is still running."""
        progress = max(0.0, min(0.999, float(progress or 0.0)))
        elapsed = max(0.0, float(elapsed or 0.0))
        if progress >= 0.05:
            predicted_total = elapsed / progress
            left = predicted_total - elapsed
        else:
            left = float(estimate_seconds) - elapsed
        return max(0.5, left)

    def queue_finish_seconds(self, jobs: list[dict[str, Any]]) -> float:
        total = 0.0
        for job in jobs:
            status = job.get("status")
            if status == "running":
                total += float(job.get("remaining_seconds") or 0.0)
            elif status == "queued":
                total += float(job.get("estimate_seconds") or 0.0)
        return total
