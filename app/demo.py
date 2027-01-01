"""Seed demo projects, models, jobs and logs for screenshots and UI tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from app.media import write_png, write_wav

if TYPE_CHECKING:
    from app.studio import Studio


DEMO_MODELS = [
    ("FLUX.2 Klein 4B FP8", "diffusion", "flux2-klein", 3.8, 6.0, "C:"),
    ("Z-Image Turbo", "diffusion", "z-image-turbo", 11.5, 8.0, "C:"),
    ("Juggernaut XI", "checkpoint", "juggernaut-xi", 6.6, 6.5, "C:"),
    ("Pony Realism V3", "checkpoint", "pony-realism", 6.5, 6.5, "C:"),
    ("FLUX.1 Dev Q4_K_S GGUF", "unet", "flux1-dev-gguf", 6.8, 7.5, "C:"),
    ("RealESRGAN x4plus", "upscale", "realesrgan", 0.06, 1.0, "C:"),
    ("Wan 2.2 TI2V-5B", "diffusion", "wan-2.2", 9.3, 8.0, "C:"),
    ("LTX-Video 2B", "checkpoint", "ltx-video-2b", 4.2, 6.0, "C:"),
    ("FramePack I2V HY fp8", "diffusion", "framepack", 12.0, 8.0, "C:"),
    ("LTX-2.5 22B Q2 GGUF", "diffusion", "ltx-2.5", 8.9, 8.0, "D:"),
    ("ACE-Step 1.5 turbo", "music", "ace-step", 4.5, 7.0, "D:"),
    ("Stable Audio Open 1.0", "music", "stable-audio", 2.4, 5.0, "D:"),
    ("F5-TTS v1", "voice", "f5-tts", 1.3, 2.0, "C:"),
    ("VoxCPM2", "voice", "voxcpm2", 3.1, 7.8, "D:"),
    ("Qwen3-TTS 1.7B", "voice", "qwen3-tts", 3.4, 5.0, "D:"),
    ("LoRA · cinematic light", "lora", "lora", 0.2, 0.4, "C:"),
]


def seed_demo(studio: "Studio") -> None:
    if studio.db.query_one("SELECT id FROM models LIMIT 1"):
        return
    models_dir = studio.data_dir / "demo-models"
    models_dir.mkdir(parents=True, exist_ok=True)
    now = studio.clock.time()
    for name, typ, family, size_gb, vram, drive in DEMO_MODELS:
        path = models_dir / f"{family}.safetensors"
        if not path.exists():
            path.write_bytes(b"GGUF" + family.encode("utf-8") + b"\0" * 64)
        studio.db.execute(
            """INSERT INTO models(name, type, family, path, size_bytes, sha256, companions, vram_gb,
               added_at, last_used, avg_seconds, status, drive)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                name,
                typ,
                family,
                str(path),
                int(size_gb * 1024**3),
                "demo" + family,
                json.dumps(["video vae", "audio vae"] if "ltx-2.5" in family else []),
                vram,
                now,
                now - 3600,
                14.0 if "klein" in family else 360.0,
                "ready",
                drive,
            ),
        )

    projects = [
        ("Camping intro", "video"),
        ("Lo-fi study beat", "music"),
        ("Thumbnail set", "image"),
    ]
    out = studio.output_dir
    for name, kind in projects:
        project = studio.create_project(name, kind)
        preview = out / f"demo_{kind}.png"
        write_png(preview, 640, 360, name, seed=len(name))
        studio.db.execute(
            """INSERT INTO assets(project_id, job_id, kind, path, prompt, model, seed, settings, created_at, tags)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (project["id"], None, "image" if kind != "music" else "music", str(preview), name, kind, 1, "{}", now, "[]"),
        )

    wav = out / "demo_take.wav"
    write_wav(wav, seconds=1.0, freq=392)
    studio.db.execute(
        """INSERT INTO assets(project_id, job_id, kind, path, prompt, model, seed, settings, created_at, tags)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (None, None, "music", str(wav), "warm lo-fi beat", "ace-step-1.5-turbo", 7, "{}", now, "[]"),
    )

    # Running + queued jobs for the status strip and Queue screen.
    running_id = studio.queue.add(
        {
            "kind": "video",
            "title": "Wan 2.2 clip",
            "model": "wan-2.2-ti2v-5b",
            "settings": {"prompt": "camping intro", "frames": 49, "width": 832, "height": 480},
            "estimate_seconds": 360,
        }
    )
    studio.queue.tick()
    studio.queue.update_progress(running_id, 0.61, "Wan 2.2 sampling")
    job = studio.queue._jobs[running_id]
    timer = studio.queue._timers.get(running_id)
    if timer is not None:
        timer.started_at = studio.clock.time() - 252
        timer.last_elapsed = 252
    job["elapsed_seconds"] = 252
    job["remaining_seconds"] = 160
    studio.queue.add(
        {
            "kind": "music",
            "title": "ACE-Step, 3 takes",
            "model": "ace-step-1.5-turbo",
            "settings": {"takes": 3, "length": 60},
            "estimate_seconds": 90,
        }
    )
    studio.queue.add(
        {
            "kind": "image",
            "title": "Klein thumbnails",
            "model": "flux2-klein",
            "settings": {"count": 4, "width": 1024, "height": 1024, "steps": 4},
            "estimate_seconds": 56,
        }
    )

    studio.logs.emit("job 118 started: FramePack 416x608, 180 frames", source="app")
    studio.logs.emit("unloading LM Studio model gemma-4-e4b", source="gpu")
    studio.logs.emit("loaded FramePackI2V_HY_fp8 (26.4 s)", source="comfy")
    studio.logs.emit("section 1/6   2.9 s/it", source="comfy")
    studio.logs.emit("section 2/6   3.0 s/it   ETA 12:41", source="comfy")
    studio.logs.emit("VRAM 7.1 / 8.0 GB  load 98%  71 C", source="gpu")
