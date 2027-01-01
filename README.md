# Lumen Studio 2.0.0

Lumen Studio is a native Windows desktop app for local AI image, video, music and voice work. The window is WPF. A hidden Python engine owns the job queue, model registry, ComfyUI, voice, whisper, LM Studio, ffmpeg and Auto Video.

The engine listens on `127.0.0.1` only and requires the per-launch token created by the desktop app.

![Home](docs/screenshots/home.png)

## Features

- **Home, Image, Video, Auto Video, Music & Audio, Projects, Library, Models, Queue & Logs, Settings**
- Auto Video writes a script you can review, then builds scenes, narration, music, captions and an MP4
- Model Manager can scan any drive, unlink or delete with confirmation, move files, and sync ComfyUI `extra_model_paths.yaml`
- One GPU job at a time, with elapsed time, ETA, progress, GPU/VRAM status and a live log
- Click an output card to open the native viewer: image zoom and pan, video and audio playback, waveform, text, Open, Show in Explorer, Copy path, Reuse settings, Delete
- Ctrl+K jumps to a screen. The taskbar shows job progress. A toast appears when a job finishes. Window size and position are remembered.
- Version **2.0.0** comes from the shared `VERSION` file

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

- Windows 10/11 x64. The published app is self-contained and does not need a separate .NET install.
- NVIDIA GPU recommended (developed against an RTX 3070 8 GB and 32 GB RAM)
- Existing installs, all optional until you use that module:
  - ComfyUI with HTTP API (default `http://127.0.0.1:8188`)
  - Voice venvs for F5-TTS, VoxCPM2, Qwen3-TTS
  - faster-whisper venv
  - LM Studio API (default `http://127.0.0.1:1235`)
  - ffmpeg / ffprobe on PATH
  - Blender (optional)

## Install

Run `LumenStudio-2.0.0-x64-setup.exe`. It installs per user, upgrades in place, and adds Start menu and desktop shortcuts.

The portable zip is `LumenStudio-2.0.0-win-x64.zip`. Start `LumenStudio.exe`.

## Setup from source

```powershell
.\install.ps1
dotnet build native/LumenStudio.sln -c Release
```

Start the engine alone:

```powershell
python -m app --headless --mock
```

Start the desktop app from a source build after the engine dependencies are installed. The app launches `python -m app` when `engine\LumenEngine.exe` is not beside it.

## Tests

```powershell
pytest tests/unit tests/integration tests/model_manager
dotnet test native/LumenStudio.Tests/LumenStudio.Tests.csproj
```

Windows CI also runs the FlaUI smoke test against the packaged app in mock mode.

## Portable Windows build

GitHub Actions builds the installer and zip on `windows-latest` and uploads `LumenStudio-2.0.0-win-x64`.
