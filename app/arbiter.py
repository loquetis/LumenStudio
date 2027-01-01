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

    def prepare(self, engine: str, job_id: str, vram_needed_gb: float = 0.0, low_vram: bool = False) -> dict[str, Any]:
        engine = engine or "comfy"
        for other in ENGINE_ORDER_BEFORE.get(engine, []):
            if other == self.current_engine or other in self.unloaders:
                self.unload(other)
        stats = self.gpu.sample()
        warning = None
        free_gb = stats.to_dict()["free_vram_mb"] / 1024.0
        if stats.available and vram_needed_gb and free_gb + 0.2 < vram_needed_gb and not low_vram:
            warning = (
                f"{engine} wants about {vram_needed_gb:.1f} GB VRAM but only {free_gb:.1f} GB is free. "
                "Low-VRAM mode is recommended."
            )
            self._log(warning)
        self.gpu.acquire(job_id)
        self.current_engine = engine
        self.current_job = str(job_id)
        self.history.append(f"acquire:{engine}:{job_id}")
        self._log(f"{engine} owns the GPU for job {job_id}")
        return {"ok": True, "warning": warning, "low_vram": bool(low_vram or (warning is not None))}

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
