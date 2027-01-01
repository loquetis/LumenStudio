"""Job queue: one GPU job at a time, pause, cancel, retry, reorder, persistence."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from app.clock import Clock
from app.db import Database
from app.estimator import Estimator
from app.gpu import GpuMonitor
from app.logs import LogBus
from app.timers import JobTimer


GPU_KINDS = {"image", "video", "music", "voice", "upscale", "transcribe", "sfx", "benchmark", "autovideo"}
TERMINAL = {"done", "failed", "cancelled"}


def gpu_job(model: str, kind: str = "image", title: str | None = None, **settings: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "model": model,
        "title": title or f"{model} job",
        "settings": settings,
        "gpu": True,
    }


class JobQueue:
    def __init__(
        self,
        db: Database | None = None,
        gpu: GpuMonitor | None = None,
        estimator: Estimator | None = None,
        logs: LogBus | None = None,
        clock: Clock | None = None,
        runner: Callable[["JobQueue", dict[str, Any]], None] | None = None,
        auto_start: bool = False,
    ) -> None:
        self.db = db
        self.gpu = gpu or GpuMonitor()
        self.estimator = estimator or Estimator(db)
        self.logs = logs
        self.clock = clock or Clock()
        self.runner = runner
        self.auto_start = auto_start
        self.paused = False
        self._lock = threading.RLock()
        self._jobs: dict[int, dict[str, Any]] = {}
        self._order: list[int] = []
        self._next_id = 1
        self._timers: dict[int, JobTimer] = {}
        self._cancel_flags: set[int] = set()
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()
        if db is not None:
            self._restore()

    def _restore(self) -> None:
        rows = self.db.query("SELECT * FROM jobs ORDER BY id")
        for row in rows:
            job = self._row_to_job(row)
            self._jobs[job["id"]] = job
            self._order.append(job["id"])
            self._next_id = max(self._next_id, job["id"] + 1)
            if job["status"] == "running":
                job["status"] = "queued"
                job["progress"] = 0
                self._persist(job)

    def _row_to_job(self, row: dict[str, Any]) -> dict[str, Any]:
        settings = row.get("settings") or "{}"
        if isinstance(settings, str):
            try:
                settings = json.loads(settings)
            except json.JSONDecodeError:
                settings = {}
        outputs = row.get("output_paths") or "[]"
        if isinstance(outputs, str):
            try:
                outputs = json.loads(outputs)
            except json.JSONDecodeError:
                outputs = []
        return {
            "id": row["id"],
            "kind": row["kind"],
            "title": row["title"],
            "status": row["status"],
            "model": row.get("model"),
            "settings": settings,
            "progress": row.get("progress") or 0,
            "estimate_seconds": row.get("estimate_seconds"),
            "elapsed_seconds": row.get("elapsed_seconds") or 0,
            "remaining_seconds": row.get("remaining_seconds"),
            "created_at": row.get("created_at"),
            "started_at": row.get("started_at"),
            "finished_at": row.get("finished_at"),
            "error": row.get("error"),
            "output_paths": outputs,
            "parent_id": row.get("parent_id"),
            "gpu": bool(row.get("gpu", 1)),
            "project_id": row.get("project_id"),
        }

    def _persist(self, job: dict[str, Any]) -> None:
        if self.db is None:
            return
        existing = self.db.query_one("SELECT id FROM jobs WHERE id = ?", (job["id"],))
        values = (
            job["kind"],
            job["title"],
            job["status"],
            job.get("model"),
            json.dumps(job.get("settings") or {}),
            job.get("progress") or 0,
            job.get("estimate_seconds"),
            job.get("elapsed_seconds") or 0,
            job.get("remaining_seconds"),
            job.get("created_at"),
            job.get("started_at"),
            job.get("finished_at"),
            job.get("error"),
            json.dumps(job.get("output_paths") or []),
            job.get("parent_id"),
            1 if job.get("gpu", True) else 0,
            job.get("project_id"),
            job["id"],
        )
        if existing:
            self.db.execute(
                """UPDATE jobs SET kind=?, title=?, status=?, model=?, settings=?, progress=?, estimate_seconds=?,
                   elapsed_seconds=?, remaining_seconds=?, created_at=?, started_at=?, finished_at=?, error=?,
                   output_paths=?, parent_id=?, gpu=?, project_id=? WHERE id=?""",
                values,
            )
        else:
            self.db.execute(
                """INSERT INTO jobs(kind, title, status, model, settings, progress, estimate_seconds, elapsed_seconds,
                   remaining_seconds, created_at, started_at, finished_at, error, output_paths, parent_id, gpu, project_id, id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )

    def add(self, spec: dict[str, Any] | None = None, **kwargs: Any) -> int:
        data = dict(spec or {})
        data.update(kwargs)
        with self._lock:
            job_id = int(data.get("id") or self._next_id)
            self._next_id = max(self._next_id, job_id + 1)
            kind = data.get("kind") or "image"
            model = data.get("model") or ""
            settings = dict(data.get("settings") or {})
            estimate = data.get("estimate_seconds")
            if estimate is None:
                payload = dict(settings)
                payload.pop("model", None)
                estimate = self.estimator.estimate(kind, model=model, **payload).seconds
            job = {
                "id": job_id,
                "kind": kind,
                "title": data.get("title") or f"{kind} job",
                "status": "queued",
                "model": model,
                "settings": settings,
                "progress": 0.0,
                "estimate_seconds": float(estimate),
                "elapsed_seconds": 0.0,
                "remaining_seconds": float(estimate),
                "created_at": self.clock.time(),
                "started_at": None,
                "finished_at": None,
                "error": None,
                "output_paths": [],
                "parent_id": data.get("parent_id"),
                "gpu": bool(data.get("gpu", kind in GPU_KINDS)),
                "project_id": data.get("project_id"),
            }
            self._jobs[job_id] = job
            self._order.append(job_id)
            self._persist(job)
            if self.logs:
                self.logs.emit(f"queued {job['title']}", source="app", job_id=job_id)
            return job_id

    def get(self, job_id: int) -> dict[str, Any]:
        self._refresh_timers()
        return dict(self._jobs[job_id])

    def state(self, job_id: int) -> str:
        return self._jobs[job_id]["status"]

    def list_jobs(self) -> list[dict[str, Any]]:
        self._refresh_timers()
        return [dict(self._jobs[i]) for i in self._order if i in self._jobs]

    def _refresh_timers(self) -> None:
        for job_id, timer in self._timers.items():
            job = self._jobs.get(job_id)
            if not job or job["status"] not in {"running", "paused"}:
                continue
            elapsed = timer.elapsed()
            job["elapsed_seconds"] = elapsed
            if job.get("stage") == "finishing":
                started = float(job.get("finishing_started_at") or self.clock.time())
                job["finishing_seconds"] = max(0.0, self.clock.time() - started)
                job["remaining_seconds"] = max(0.5, float(job.get("remaining_seconds") or 0.5))
            else:
                job["remaining_seconds"] = self.estimator.remaining(
                    float(job.get("estimate_seconds") or 0), elapsed, float(job.get("progress") or 0)
                )

    def tick(self) -> dict[str, Any] | None:
        with self._lock:
            if self.paused:
                return None
            running_gpu = [j for j in self._jobs.values() if j["status"] == "running" and j.get("gpu")]
            started = None
            for job_id in self._order:
                job = self._jobs[job_id]
                if job["status"] != "queued":
                    continue
                if job.get("parent_id"):
                    continue
                if job.get("gpu") and running_gpu:
                    continue
                self._start(job)
                started = job
                if job.get("gpu"):
                    break
            return dict(started) if started else None

    def _start(self, job: dict[str, Any]) -> None:
        job["status"] = "running"
        job["started_at"] = self.clock.time()
        timer = JobTimer(job_id=str(job["id"]), clock=self.clock)
        timer.start()
        timer.start_stage("load")
        self._timers[job["id"]] = timer
        if job.get("gpu"):
            self.gpu.acquire(str(job["id"]))
        self._persist(job)
        if self.logs:
            self.logs.emit(f"job {job['id']} started: {job['title']}", source="app", job_id=job["id"])
        if self.runner and self.auto_start:
            thread = threading.Thread(target=self._run_job, args=(job["id"],), daemon=True)
            thread.start()

    def _run_job(self, job_id: int) -> None:
        try:
            if self.runner:
                self.runner(self, self._jobs[job_id])
            if self.state(job_id) == "running":
                self.complete(job_id)
        except Exception as exc:
            self.fail(job_id, str(exc))

    def update_progress(
        self,
        job_id: int,
        progress: float,
        message: str | None = None,
        stage: str | None = None,
        finishing: bool = False,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] != "running":
                return
            job["progress"] = max(0.0, min(1.0, float(progress)))
            if stage:
                job["stage"] = stage
            if message:
                job["stage_message"] = message
            if finishing or stage == "finishing":
                job["stage"] = "finishing"
                if not job.get("finishing_started_at"):
                    job["finishing_started_at"] = self.clock.time()
            timer = self._timers.get(job_id)
            if timer:
                if job["progress"] >= 0.08 and "load" in timer.stages and timer.stages["load"].ended_at is None:
                    timer.stop_stage("load")
                    timer.start_stage("generate")
                job["elapsed_seconds"] = timer.elapsed()
                if job.get("stage") == "finishing":
                    started = float(job.get("finishing_started_at") or self.clock.time())
                    job["finishing_seconds"] = max(0.0, self.clock.time() - started)
                    job["remaining_seconds"] = max(0.5, float(job.get("remaining_seconds") or 0.5))
                else:
                    job["remaining_seconds"] = self.estimator.remaining(
                        float(job.get("estimate_seconds") or 0), job["elapsed_seconds"], job["progress"]
                    )
            self._persist(job)
            if message and self.logs:
                self.logs.emit(message, source="app", job_id=job_id)

    def complete(self, job_id: int, outputs: list[str] | None = None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] in TERMINAL:
                return
            timer = self._timers.get(job_id)
            if timer:
                if "generate" in timer.stages:
                    timer.stop_stage("generate")
                timer.stop()
                job["elapsed_seconds"] = timer.elapsed()
            elif job.get("started_at"):
                job["elapsed_seconds"] = max(0.0, self.clock.time() - float(job["started_at"]))
            job["status"] = "done"
            job["progress"] = 1.0
            job["remaining_seconds"] = 0.0
            job["finished_at"] = self.clock.time()
            if outputs:
                job["output_paths"] = outputs
            if job.get("gpu"):
                self.gpu.release(str(job_id))
            self.estimator.record(
                job["kind"],
                job.get("model") or "",
                settings=job.get("settings") or {},
                seconds=float(job.get("elapsed_seconds") or 0) or 0.01,
                job_id=job_id,
                status="done",
                created_at=self.clock.time(),
            )
            self._persist(job)
            if self.logs:
                self.logs.emit(f"job {job_id} finished in {job['elapsed_seconds']:.1f}s", source="app", job_id=job_id)

    def fail(self, job_id: int, error: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            timer = self._timers.get(job_id)
            if timer:
                timer.stop()
                job["elapsed_seconds"] = timer.elapsed()
            job["status"] = "failed"
            job["error"] = error
            job["finished_at"] = self.clock.time()
            job["remaining_seconds"] = 0.0
            if job.get("gpu"):
                self.gpu.release(str(job_id))
            self._persist(job)
            if not job.get("parent_id"):
                self._block_children(job_id, "blocked")
            if self.logs:
                self.logs.emit(error, source="app", level="error", job_id=job_id)

    def requeue_blocked_children(self, parent_id: int) -> None:
        with self._lock:
            for child in self._jobs.values():
                if child.get("parent_id") == parent_id and child.get("status") in {"blocked", "failed", "cancelled"}:
                    child["status"] = "queued"
                    child["error"] = None
                    self._persist(child)

    def _block_children(self, parent_id: int, status: str) -> None:
        for child in self._jobs.values():
            if child.get("parent_id") != parent_id:
                continue
            if child.get("status") in {"queued", "running", "paused"}:
                child["status"] = status
                child["remaining_seconds"] = 0.0
                child["error"] = child.get("error") or "Parent job stopped before this step ran."
                self._persist(child)

    def cancel(self, job_id: int) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job["status"] in TERMINAL:
                return
            self._cancel_flags.add(job_id)
            timer = self._timers.get(job_id)
            if timer:
                timer.stop()
                job["elapsed_seconds"] = timer.elapsed()
            job["status"] = "cancelled"
            job["finished_at"] = self.clock.time()
            job["remaining_seconds"] = 0.0
            if job.get("gpu"):
                self.gpu.release(str(job_id))
            self._persist(job)
            if not job.get("parent_id"):
                self._block_children(job_id, "blocked")
            if self.logs:
                self.logs.emit(f"job {job_id} cancelled", source="app", job_id=job_id)

    def retry(self, job_id: int) -> int:
        job = self.get(job_id)
        return self.add(
            {
                "kind": job["kind"],
                "title": job["title"],
                "model": job.get("model"),
                "settings": job.get("settings") or {},
                "gpu": job.get("gpu", True),
                "project_id": job.get("project_id"),
            }
        )

    def pause(self) -> None:
        self.paused = True
        with self._lock:
            for job in self._jobs.values():
                if job["status"] == "running":
                    timer = self._timers.get(job["id"])
                    if timer:
                        timer.pause()
                    job["status"] = "paused"

    def resume(self) -> None:
        self.paused = False
        with self._lock:
            for job in self._jobs.values():
                if job["status"] == "paused":
                    timer = self._timers.get(job["id"])
                    if timer:
                        timer.resume()
                    job["status"] = "running"

    def reorder(self, job_ids: list[int]) -> None:
        with self._lock:
            known = [i for i in job_ids if i in self._jobs]
            rest = [i for i in self._order if i not in known]
            self._order = known + rest

    def cancelled(self, job_id: int) -> bool:
        return job_id in self._cancel_flags or self.state(job_id) == "cancelled"

    def start_worker(self, interval: float = 0.2) -> None:
        if self._worker and self._worker.is_alive():
            return
        self.auto_start = True
        self._stop.clear()

        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.tick()
                    self._refresh_timers()
                except Exception:
                    pass
                time.sleep(interval)

        self._worker = threading.Thread(target=loop, daemon=True)
        self._worker.start()

    def stop_worker(self) -> None:
        self._stop.set()

    def snapshot(self) -> dict[str, Any]:
        jobs = self.list_jobs()
        running = next((j for j in jobs if j["status"] in {"running", "paused"}), None)
        queued = [j for j in jobs if j["status"] == "queued" and not j.get("parent_id")]
        return {
            "paused": self.paused,
            "jobs": jobs,
            "running": running,
            "queued_count": len(queued),
            "queue_finish_seconds": self.estimator.queue_finish_seconds(jobs),
        }
