"""GPU monitor via nvidia-smi, with a fake implementation for tests."""

from __future__ import annotations

import os
import shutil
import threading
import time
from dataclasses import dataclass
from typing import Any

from app.proc import run as proc_run


@dataclass
class GpuStats:
    name: str = "CPU (no NVIDIA GPU)"
    vram_used_mb: float = 0.0
    vram_total_mb: float = 0.0
    load_percent: float = 0.0
    temperature_c: float = 0.0
    power_w: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "vram_used_mb": self.vram_used_mb,
            "vram_total_mb": self.vram_total_mb,
            "vram_used_gb": round(self.vram_used_mb / 1024.0, 2),
            "vram_total_gb": round(self.vram_total_mb / 1024.0, 2) if self.vram_total_mb else 0.0,
            "load_percent": self.load_percent,
            "temperature_c": self.temperature_c,
            "power_w": self.power_w,
            "ram_used_gb": self.ram_used_gb,
            "ram_total_gb": self.ram_total_gb,
            "available": self.available,
            "free_vram_mb": max(0.0, self.vram_total_mb - self.vram_used_mb),
        }


class GpuMonitor:
    def __init__(self, nvidia_smi: str = "nvidia-smi", cache_seconds: float = 2.5) -> None:
        self.nvidia_smi = nvidia_smi
        self.cache_seconds = cache_seconds
        self.owner: str | None = None
        self.max_concurrent_owners = 0
        self._owners: set[str] = set()
        self._lock = threading.Lock()
        self._cache: GpuStats | None = None
        self._cache_at = 0.0
        self.sample_calls = 0

    def acquire(self, job_id: str) -> None:
        self._owners.add(str(job_id))
        self.owner = str(job_id)
        self.max_concurrent_owners = max(self.max_concurrent_owners, len(self._owners))

    def release(self, job_id: str | None = None) -> None:
        if job_id is None:
            self._owners.clear()
        else:
            self._owners.discard(str(job_id))
        self.owner = next(iter(self._owners), None)

    def sample(self, force: bool = False) -> GpuStats:
        now = time.monotonic()
        with self._lock:
            if not force and self._cache is not None and (now - self._cache_at) < self.cache_seconds:
                return self._cache
        stats = self._sample_uncached()
        with self._lock:
            self._cache = stats
            self._cache_at = time.monotonic()
        return stats

    def _sample_uncached(self) -> GpuStats:
        self.sample_calls += 1
        stats = GpuStats()
        try:
            import psutil

            vm = psutil.virtual_memory()
            stats.ram_used_gb = round((vm.total - vm.available) / (1024**3), 1)
            stats.ram_total_gb = round(vm.total / (1024**3), 1)
        except Exception:
            pass
        binary = shutil.which(self.nvidia_smi) or (self.nvidia_smi if self.nvidia_smi else None)
        if not binary:
            return stats
        try:
            cmd = [
                binary,
                "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
                "--format=csv,noheader,nounits",
            ]
            if os.name == "nt" and str(binary).lower().endswith((".bat", ".cmd")):
                cmd = ["cmd", "/c", *cmd]
            proc = proc_run(
                cmd,
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return stats
            parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 6:
                stats.name = parts[0]
                stats.vram_used_mb = float(parts[1] or 0)
                stats.vram_total_mb = float(parts[2] or 0)
                stats.load_percent = float(parts[3] or 0)
                stats.temperature_c = float(parts[4] or 0)
                stats.power_w = float(parts[5] or 0)
                stats.available = True
        except Exception:
            return stats
        return stats

    def free_vram_mb(self) -> float:
        stats = self.sample()
        return max(0.0, stats.vram_total_mb - stats.vram_used_mb)


class FakeGPU(GpuMonitor):
    """In-memory GPU used by unit tests and demo mode."""

    def __init__(self, total_mb: float = 8192.0, used_mb: float = 1900.0) -> None:
        super().__init__(nvidia_smi="nvidia-smi-fake")
        self.total_mb = total_mb
        self.used_mb = used_mb
        self.load_percent = 12.0
        self.temperature_c = 48.0
        self.power_w = 45.0
        self.ram_used_gb = 18.0
        self.ram_total_gb = 32.0
        self.name = "NVIDIA GeForce RTX 3070"

    def sample(self, force: bool = False) -> GpuStats:
        return GpuStats(
            name=self.name,
            vram_used_mb=self.used_mb,
            vram_total_mb=self.total_mb,
            load_percent=self.load_percent,
            temperature_c=self.temperature_c,
            power_w=self.power_w,
            ram_used_gb=self.ram_used_gb,
            ram_total_gb=self.ram_total_gb,
            available=True,
        )

    def free_vram_mb(self) -> float:
        return max(0.0, self.total_mb - self.used_mb)
