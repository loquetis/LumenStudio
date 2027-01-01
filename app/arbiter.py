"""GPU arbiter: one owner at a time, unload previous engines, always clean up."""

from __future__ import annotations

from typing import Any, Callable

from app.gpu import GpuMonitor
from app.logs import LogBus


ENGINE_ORDER_BEFORE = {
    "comfy": ["lmstudio"],
    "whisper": ["comfy", "lmstudio", "voice"],
    "voice": ["comfy", "lmstudio", "whisper"],
    "lmstudio": ["comfy", "whisper", "voice"],
    "ffmpeg": [],
}

# Typical working-set needs on the RTX 3070. Used for an informational note only.
MODEL_VRAM_GB = {
    "flux2-klein": 4.5,
    "z-image-turbo": 6.5,
    "juggernaut-xi": 6.5,
    "pony-realism": 6.5,
    "flux1-dev-gguf": 7.0,
    "realesrgan-x4plus": 2.0,
    "wan-2.2-ti2v-5b": 7.5,
    "ltx-video-2b": 6.5,
    "ltx-2.5": 7.5,
    "framepack": 7.5,
    "ace-step-1.5-turbo": 6.0,
    "stable-audio-open": 5.5,
    "f5-tts": 4.0,
    "voxcpm2": 5.0,
    "qwen3-tts": 5.5,
    "whisper-small": 2.5,
    "whisper-large-v3-turbo": 4.0,
}


def vram_needed_for(model: str | None, engine: str = "comfy") -> float:
    key = (model or "").strip().lower()
    if key in MODEL_VRAM_GB:
        return MODEL_VRAM_GB[key]
    for name, need in MODEL_VRAM_GB.items():
        if name in key or key in name:
            return need
    return {"voice": 4.0, "whisper": 2.5, "comfy": 6.0}.get(engine, 4.0)


class GpuArbiter:
    def __init__(
        self,
        gpu: GpuMonitor,
        logs: LogBus | None = None,
        unloaders: dict[str, Callable[[], None]] | None = None,
    ) -> None:
        self.gpu = gpu
        self.logs = logs
        self.unloaders = unloaders or {}
        self.current_engine: str | None = None
        self.current_job: str | None = None
        self.history: list[str] = []

    def _log(self, message: str, job_id: int | None = None) -> None:
        if self.logs:
            self.logs.emit(message, source="gpu", job_id=job_id)

    def prepare(
        self,
        engine: str,
        job_id: str,
        vram_needed_gb: float = 0.0,
        low_vram: bool = False,
        model: str | None = None,
    ) -> dict[str, Any]:
        engine = engine or "comfy"
        for other in ENGINE_ORDER_BEFORE.get(engine, []):
            if other == self.current_engine or other in self.unloaders:
                self.unload(other)
        stats = self.gpu.sample(force=True)
        note = None
        free_gb = stats.to_dict()["free_vram_mb"] / 1024.0
        needed = float(vram_needed_gb or 0.0) or vram_needed_for(model, engine)
        label = model or engine
        if stats.available and needed and free_gb + 0.2 < needed:
            note = (
                f"{label} typically uses about {needed:.1f} GB VRAM. "
                f"{free_gb:.1f} GB is free after unloading other engines. "
                "The job can still run with offload."
            )
            if self.logs:
                self.logs.emit(note, source="gpu", level="info", job_id=int(job_id) if str(job_id).isdigit() else None)
        self.gpu.acquire(job_id)
        self.current_engine = engine
        self.current_job = str(job_id)
        self.history.append(f"acquire:{engine}:{job_id}")
        self._log(f"{engine} owns the GPU for job {job_id}")
        return {"ok": True, "warning": None, "note": note, "low_vram": bool(low_vram), "free_vram_gb": free_gb, "needed_gb": needed}

    def unload(self, engine: str) -> None:
        fn = self.unloaders.get(engine)
        if fn:
            try:
                fn()
            except Exception as exc:
                self._log(f"Failed to unload {engine}: {exc}")
        self.history.append(f"unload:{engine}")
        if engine == "lmstudio":
            self._log("unloading LM Studio model")
        elif engine == "comfy":
            self._log("freeing ComfyUI models")
        if self.current_engine == engine:
            self.current_engine = None

    def release(self, job_id: str | None = None, keep_warm: bool = False) -> None:
        jid = str(job_id) if job_id is not None else self.current_job
        if not keep_warm and self.current_engine:
            self.unload(self.current_engine)
        if jid:
            self.gpu.release(jid)
        else:
            self.gpu.release(None)
        self.history.append(f"release:{jid}")
        self.current_job = None
        if not keep_warm:
            self.current_engine = None
        self._log("GPU released")

    def check_conflict(self, busy_ports: list[int] | None = None) -> str | None:
        if busy_ports:
            return "Another app may already be using the GPU or ComfyUI."
        return None
