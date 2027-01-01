"""FastAPI application: REST + server-sent events, localhost only."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.studio import Studio
from app.version import APP_NAME, __version__


WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class UTF8JSONResponse(JSONResponse):
    media_type = "application/json; charset=utf-8"


class SettingsPatch(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class GenerateBody(BaseModel):
    model_config = {"extra": "allow"}


def create_app(studio: Studio) -> FastAPI:
    app = FastAPI(title=APP_NAME, version=__version__, default_response_class=UTF8JSONResponse)

    @app.middleware("http")
    async def require_launch_token(request: Request, call_next):
        expected = os.environ.get("LUMEN_API_TOKEN") or ""
        if expected and request.url.path.startswith("/api"):
            got = request.headers.get("x-lumen-token") or request.query_params.get("token") or ""
            if got != expected:
                return UTF8JSONResponse({"detail": "unauthorized"}, status_code=401)
        return await call_next(request)
    app.state.studio = studio
    listeners: list[asyncio.Queue] = []

    def push_event(payload: dict[str, Any]) -> None:
        for queue in list(listeners):
            try:
                queue.put_nowait(payload)
            except Exception:
                pass

    def on_log(line) -> None:
        push_event({"type": "log", "line": line.to_dict()})

    studio.logs.subscribe(on_log)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "name": APP_NAME}

    @app.get("/api/about")
    def about() -> dict[str, Any]:
        return studio.about()

    @app.get("/api/dashboard")
    def dashboard() -> dict[str, Any]:
        return studio.dashboard()

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        return studio.settings.as_dict()

    @app.put("/api/settings")
    def put_settings(body: SettingsPatch) -> dict[str, Any]:
        data = studio.settings.update(body.values)
        studio.refresh_clients()
        return data

    @app.get("/api/gpu")
    def gpu() -> dict[str, Any]:
        return studio.gpu_stats()

    @app.post("/api/estimate")
    def estimate(body: dict[str, Any]) -> dict[str, Any]:
        kind = str(body.get("kind") or "image")
        settings = dict(body.get("settings") or body)
        return studio.estimate(kind, settings)

    @app.get("/api/models")
    def list_models(type: str | None = None, search: str | None = None) -> dict[str, Any]:
        return {
            "models": studio.registry.list_models(type_filter=type, search=search),
            "folders": studio.registry.list_storage_folders(),
            "storage": studio.registry.storage_report(),
        }

    @app.post("/api/models/add")
    def add_model(body: dict[str, Any]) -> dict[str, Any]:
        try:
            model = studio.registry.register(
                body["path"],
                name=body.get("name"),
                type=body.get("type"),
                copy_to=body.get("copy_to"),
                move=bool(body.get("move")),
            )
            return model
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/models/scan")
    def scan_models(body: dict[str, Any] | None = None) -> dict[str, Any]:
        folders = (body or {}).get("folders")
        return studio.registry.scan(folders)

    @app.post("/api/models/yaml-sync")
    def yaml_sync() -> dict[str, Any]:
        folders = [item["path"] for item in studio.registry.list_storage_folders()]
        if studio.registry.yaml_sync:
            studio.registry.yaml_sync.sync_folders(folders)
        return {"ok": True, "folders": folders, "path": str(studio.settings.extra_model_paths_file() or "")}

    @app.post("/api/models/storage")
    def add_storage(body: dict[str, Any]) -> dict[str, Any]:
        try:
            return studio.registry.add_storage_folder(body["path"], body.get("label"))
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/models/{model_id}/unlink")
    def unlink_model(model_id: int) -> dict[str, Any]:
        try:
            return studio.registry.unlink(model_id)
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/models/{model_id}/delete")
    def delete_model(model_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            return studio.registry.delete(model_id, confirm=bool((body or {}).get("confirm")))
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/models/{model_id}/move")
    def move_model(model_id: int, body: dict[str, Any]) -> dict[str, Any]:
        try:
            return studio.registry.move(model_id, body["target"])
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/models/{model_id}/verify")
    def verify_model(model_id: int) -> dict[str, Any]:
        return studio.registry.verify(model_id)

    @app.get("/api/jobs")
    def jobs() -> dict[str, Any]:
        return studio.queue.snapshot()

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: int) -> dict[str, Any]:
        studio.queue.cancel(job_id)
        return studio.queue.get(job_id)

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: int) -> dict[str, Any]:
        new_id = studio.queue.retry(job_id)
        return studio.queue.get(new_id)

    @app.post("/api/queue/pause")
    def pause_queue() -> dict[str, Any]:
        studio.queue.pause()
        return studio.queue.snapshot()

    @app.post("/api/queue/resume")
    def resume_queue() -> dict[str, Any]:
        studio.queue.resume()
        return studio.queue.snapshot()

    @app.post("/api/queue/reorder")
    def reorder(body: dict[str, Any]) -> dict[str, Any]:
        studio.queue.reorder(list(body.get("ids") or []))
        return studio.queue.snapshot()

    @app.post("/api/generate/image")
    def gen_image(body: dict[str, Any]) -> dict[str, Any]:
        return studio.generate_image(**body)

    @app.post("/api/generate/video")
    def gen_video(body: dict[str, Any]) -> dict[str, Any]:
        return studio.generate_video(**body)

    @app.post("/api/generate/music")
    def gen_music(body: dict[str, Any]) -> dict[str, Any]:
        return studio.generate_music(**body)

    @app.post("/api/generate/voice")
    def gen_voice(body: dict[str, Any]) -> dict[str, Any]:
        return studio.generate_voice(**body)

    @app.post("/api/generate/transcribe")
    def gen_transcribe(body: dict[str, Any]) -> dict[str, Any]:
        return studio.transcribe(**body)

    @app.post("/api/generate/upscale")
    def gen_upscale(body: dict[str, Any]) -> dict[str, Any]:
        return studio.upscale(**body)

    @app.post("/api/autovideo/start")
    def autovideo_start(body: dict[str, Any]) -> dict[str, Any]:
        try:
            return studio.start_autovideo(**body)
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/autovideo/{job_id}")
    def autovideo_get(job_id: int) -> dict[str, Any]:
        return studio.autovideo_state(job_id)

    @app.post("/api/autovideo/{job_id}/approve")
    def autovideo_approve(job_id: int, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = body or {}
        return studio.approve_autovideo(job_id, payload.get("plan"))

    @app.post("/api/autovideo/{job_id}/retry")
    def autovideo_retry(job_id: int) -> dict[str, Any]:
        return studio.retry_autovideo(job_id)

    @app.get("/api/voices")
    def voices() -> dict[str, Any]:
        return {"voices": studio.list_voice_refs()}

    @app.post("/api/comfy/start")
    def start_comfy() -> dict[str, Any]:
        try:
            return studio.start_comfyui()
        except Exception as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/assistant")
    def assistant(body: dict[str, Any]) -> dict[str, Any]:
        return studio.assistant(str(body.get("task") or "prompt"), str(body.get("text") or ""), body.get("model"))

    @app.get("/api/projects")
    def projects() -> dict[str, Any]:
        return {"projects": studio.list_projects()}

    @app.post("/api/projects")
    def create_project(body: dict[str, Any]) -> dict[str, Any]:
        return studio.create_project(str(body.get("name") or "Untitled"), str(body.get("kind") or "mixed"))

    @app.get("/api/library")
    def library(kind: str | None = None, search: str | None = None) -> dict[str, Any]:
        return {"assets": studio.list_assets(kind=kind, search=search)}

    @app.get("/api/logs")
    def logs(
        source: str | None = None,
        level: str | None = None,
        job_id: int | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        return {"lines": studio.logs.lines(source=source, level=level, job_id=job_id, search=search)}

    @app.get("/api/logs/export")
    def export_logs(
        source: str | None = None,
        level: str | None = None,
        job_id: int | None = None,
        search: str | None = None,
    ) -> PlainTextResponse:
        text = studio.logs.export(source=source, level=level, job_id=job_id, search=search)
        return PlainTextResponse(text, headers={"Content-Disposition": "attachment; filename=lumen-studio.log"})

    @app.get("/api/media")
    def media(path: str = Query(...)) -> FileResponse:
        try:
            resolved = studio.resolve_asset_path(path)
        except Exception as exc:
            status = getattr(exc, "status", 404)
            raise HTTPException(status, str(exc)) from exc
        return FileResponse(resolved, headers={"Accept-Ranges": "bytes"})

    @app.get("/api/thumb")
    def thumb(path: str = Query(...)) -> FileResponse:
        try:
            resolved = studio.thumbnail_for(path)
        except Exception as exc:
            status = getattr(exc, "status", 404)
            raise HTTPException(status, str(exc)) from exc
        return FileResponse(resolved, media_type="image/png")

    @app.get("/api/assets/text")
    def asset_text(path: str = Query(...)) -> dict[str, Any]:
        try:
            resolved = studio.resolve_asset_path(path)
        except Exception as exc:
            status = getattr(exc, "status", 404)
            raise HTTPException(status, str(exc)) from exc
        return {"path": str(resolved), "text": resolved.read_text(encoding="utf-8", errors="replace")}

    @app.post("/api/assets/open")
    def asset_open(body: dict[str, Any]) -> dict[str, Any]:
        try:
            return studio.open_asset(str(body.get("path") or ""), str(body.get("mode") or "open"))
        except Exception as exc:
            status = getattr(exc, "status", 400)
            raise HTTPException(status, str(exc)) from exc

    @app.post("/api/assets/delete")
    def asset_delete(body: dict[str, Any]) -> dict[str, Any]:
        try:
            return studio.delete_asset(int(body.get("id") or 0))
        except Exception as exc:
            status = getattr(exc, "status", 400)
            raise HTTPException(status, str(exc)) from exc

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        queue: asyncio.Queue = asyncio.Queue()
        listeners.append(queue)

        async def gen():
            try:
                yield f"data: {json.dumps({'type': 'hello', 'version': __version__}, ensure_ascii=False)}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        payload = await asyncio.wait_for(queue.get(), timeout=1.0)
                        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        snap = {
                            "type": "tick",
                            "queue": studio.queue.snapshot(),
                            "gpu": studio.gpu_stats(),
                        }
                        yield f"data: {json.dumps(snap, ensure_ascii=False)}\n\n"
            finally:
                if queue in listeners:
                    listeners.remove(queue)

        return StreamingResponse(gen(), media_type="text/event-stream; charset=utf-8")

    @app.post("/api/shutdown")
    def shutdown() -> dict[str, Any]:
        studio.stop()
        return {"ok": True}

    # The HTML UI is not served. It remains on disk only when LUMEN_WEB_UI=1 for local debugging.
    if os.environ.get("LUMEN_WEB_UI") == "1" and WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/")
        def index() -> HTMLResponse:
            html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
            html = html.replace("{{VERSION}}", __version__)
            return HTMLResponse(html)

    return app
