# Lumen Studio 1.0.4

Lumen Studio is a standalone Windows desktop app for local AI image, video, music and voice work. It drives the engines already on the PC (ComfyUI, voice venvs, whisper, LM Studio, ffmpeg, optional Blender) instead of bundling duplicate copies of those tools.

The UI is a dark studio layout: basic settings first, Advanced panels folded, a job queue with elapsed time and ETA, a live log, and a Model Manager that can use any folder or drive.

![Home](docs/screenshots/home.png)

## Features

- **Home, Image, Video, Auto Video, Music & Audio, Models, Queue & Logs, Projects, Library, Settings**
- Auto Video: enter a topic and Lumen writes a script, generates scenes, narration, music and captions, then exports an MP4
- Image generate / edit / upscale with model, prompt, size, seed, count, and Advanced sampler, LoRA, VAE and low-VRAM options
- Video generate with Wan 2.2, LTX-Video 2B, FramePack and LTX-2.5 options, plus a timeline strip
- Music and audio: ACE-Step, Stable Audio, F5-TTS, VoxCPM2, Qwen3-TTS, whisper transcription
- Prompt helper through LM Studio (Gemma 4 E4B by default)
- Every generate action goes through the job queue, **one GPU job at a time**
- Elapsed timer, learned ETA (seeded with the design estimate table), progress, GPU/VRAM monitor (`nvidia-smi`)
- Live log console with source filters and export
- Project and asset history, reuse settings
- Model Manager: add or import from any folder, scan, SHA-256, unlink vs delete-to-Recycle-Bin, move storage, sync ComfyUI `extra_model_paths.yaml` (backup first)
- Version **1.0.4** shown in the header, sidebar and About line in Settings
- Click any output card to open a viewer for images, video, audio and text

## Screenshots

| Screen | File |
| --- | --- |
| Home | [docs/screenshots/home.png](docs/screenshots/home.png) |
| Image | [docs/screenshots/image.png](docs/screenshots/image.png) |
| Video | [docs/screenshots/video.png](docs/screenshots/video.png) |
| Auto Video | [docs/screenshots/autovideo.png](docs/screenshots/autovideo.png) |
| Music & Audio | [docs/screenshots/music.png](docs/screenshots/music.png) |
| Models | [docs/screenshots/models.png](docs/screenshots/models.png) |
| Queue & Logs | [docs/screenshots/queue.png](docs/screenshots/queue.png) |
| Settings | [docs/screenshots/settings.png](docs/screenshots/settings.png) |
| Library | [docs/screenshots/library.png](docs/screenshots/library.png) |
| Projects | [docs/screenshots/projects.png](docs/screenshots/projects.png) |
| Viewer | [docs/screenshots/viewer.png](docs/screenshots/viewer.png) |

## Requirements

- Windows 10/11 with Edge WebView2 (the desktop window). The same backend also runs headless for tests.
- Python 3.11 or newer
- NVIDIA GPU recommended (developed against an RTX 3070 8 GB and 32 GB RAM)
- Existing installs, all optional until you use that module:
  - ComfyUI with HTTP API (default `http://127.0.0.1:8188`)
  - Voice venvs for F5-TTS, VoxCPM2, Qwen3-TTS
  - faster-whisper venv
  - LM Studio API (default `http://127.0.0.1:1235`)
  - ffmpeg / ffprobe on PATH
  - Blender (optional)

Node.js and Rust are **not** required.

## Setup from source

```powershell
.\install.ps1
```

Or:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the app:

```powershell
.\Start` Lumen` Studio.bat
```

Headless / mock (no GPU, used by tests and screenshots):

```powershell
python -m app --headless --mock
python -m app --headless --demo
```

## Configuring paths

Open **Settings**. Every engine path is editable:

- ComfyUI URL and folder
- `extra_model_paths.yaml`
- LM Studio URL
- ffmpeg, ffprobe, Blender
- F5-TTS, VoxCPM2, Qwen3-TTS and whisper venvs
- Output and managed-model folders

Suggested CUBE-ALIEN locations (ComfyUI portable, `D:\AI\Models`, the three TTS venvs) appear as hints only. Models can live on C:, D:, E: or any other folder. Add storage folders from **Models → Storage folders**, then **Scan folders**.

Lumen Studio writes only the `lumen_*` sections of `extra_model_paths.yaml` and leaves existing sections such as `videostudio_d_models` in place. A `.yaml.bak` copy is written before each change.

## Model Manager

- **Add model**: register a file in place, or copy/move it into a managed folder
- **Scan folders**: find new files and flag missing ones
- **Unlink**: remove from the app, keep the file
- **Delete file**: confirmation, then Recycle Bin
- **Move to…**: copy, hash-check, then update the registry
- SHA-256 is stored at register time and can be verified later

LoRAs are treated as ordinary add-on models.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
playwright install chromium
python -m pytest tests/unit tests/integration tests/model_manager tests/e2e
python -m pytest tests/gpu --run-gpu
```

GPU smoke tests and benchmarks stay behind `--run-gpu` and are meant for the target PC. CI runs unit, integration, Model Manager and Playwright UI tests on Windows, with coverage targets of 85% overall and 90% for the registry, estimator, queue and GPU arbiter.

## Windows build

GitHub Actions builds `LumenStudio-1.0.4-win-x64` (folder + zip) on `windows-latest` and uploads it as a workflow artifact.

Local packaging:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_windows.ps1
```

## Architecture

Python backend (FastAPI on `127.0.0.1`) + web UI in a native WebView2 window via pywebview. ComfyUI is driven through its HTTP API. Voice and whisper engines run as subprocesses inside their own venvs.

## License

MIT. See [LICENSE](LICENSE).
