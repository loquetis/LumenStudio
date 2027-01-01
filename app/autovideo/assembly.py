"""ffmpeg command builders and assembly helpers, adapted from VideoScope."""

from __future__ import annotations

from pathlib import Path
from typing import Any

ASPECT_SIZES = {
    "16:9": {"720p": (1280, 720), "1080p": (1920, 1080)},
    "9:16": {"720p": (720, 1280), "1080p": (1080, 1920)},
    "1:1": {"720p": (720, 720), "1080p": (1080, 1080)},
}


def frame_size(aspect: str, resolution: str) -> tuple[int, int]:
    table = ASPECT_SIZES.get(aspect) or ASPECT_SIZES["16:9"]
    return table.get(resolution) or table["720p"]


def ken_burns_command(still: Path, dest: Path, duration: float, width: int, height: int, fps: int = 30) -> list[str]:
    frames = max(1, int(round(float(duration) * fps)))
    vf = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2},"
        f"zoompan=z='min(zoom+0.0008,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
    )
    return ["-loop", "1", "-i", str(still), "-t", f"{float(duration):.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)]


def fit_clip_command(clip: Path, dest: Path, duration: float, width: int, height: int, fps: int = 30) -> list[str]:
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps}"
    return ["-stream_loop", "-1", "-i", str(clip), "-t", f"{float(duration):.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)]


def concat_list(paths: list[Path]) -> str:
    return "".join(f"file '{path.as_posix()}'\n" for path in paths)


def concat_command(list_file: Path, dest: Path, audio: bool = False) -> list[str]:
    args = ["-f", "concat", "-safe", "0", "-i", str(list_file)]
    if audio:
        args += ["-ar", "48000", "-ac", "2"]
    else:
        args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30"]
    args.append(str(dest))
    return args


def duck_mix_filter(duck_db: float = -19.0, lufs: float = -14.0, true_peak: float = -1.0) -> str:
    gain = 10 ** (duck_db / 20.0)
    return (
        "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vsc][vmix];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={gain:.4f},afade=t=in:st=0:d=0.4[m];"
        "[m][vsc]sidechaincompress=threshold=0.02:ratio=6:attack=40:release=450[mduck];"
        f"[vmix][mduck]amix=inputs=2:duration=first:normalize=0,loudnorm=I={lufs}:TP={true_peak}:LRA=11[out]"
    )


def mix_command(narration: Path, music: Path | None, dest: Path, lufs: float = -14.0, true_peak: float = -1.0) -> list[str]:
    if music is None:
        return ["-i", str(narration), "-af", f"loudnorm=I={lufs}:TP={true_peak}:LRA=11", "-ar", "48000", "-ac", "2", str(dest)]
    return [
        "-i",
        str(narration),
        "-stream_loop",
        "-1",
        "-i",
        str(music),
        "-filter_complex",
        duck_mix_filter(lufs=lufs, true_peak=true_peak),
        "-map",
        "[out]",
        "-ar",
        "48000",
        "-ac",
        "2",
        str(dest),
    ]


def caption_force_style(
    height: int = 720,
    font_size: int | None = None,
    box: bool = False,
) -> str:
    size = int(font_size or max(18, round(height / 16)))
    margin = max(28, round(height * 0.08))
    border = 4 if box else 3
    style = (
        f"FontName=Segoe UI,Bold=1,FontSize={size},PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle={3 if box else 1},"
        f"Outline={border},Shadow=2,Alignment=2,MarginV={margin},MarginL=48,MarginR=48"
    )
    return style


def pad_audio_command(src: Path, dest: Path, duration: float) -> list[str]:
    return ["-i", str(src), "-af", f"apad=whole_dur={float(duration):.3f}", "-t", f"{float(duration):.3f}", str(dest)]


def mux_command(
    video: Path,
    audio: Path,
    dest: Path,
    captions: Path | None = None,
    height: int = 720,
    caption_size: int | None = None,
    caption_box: bool = False,
    duration: float | None = None,
) -> list[str]:
    args = ["-i", str(video), "-i", str(audio)]
    if captions is not None:
        escaped = captions.as_posix().replace(":", "\\:").replace("'", r"\'")
        style = caption_force_style(height, caption_size, caption_box).replace("'", r"\'")
        args += ["-vf", f"subtitles='{escaped}':force_style='{style}'"]
    args += ["-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    if duration:
        args += ["-t", f"{float(duration):.3f}"]
    else:
        args += ["-shortest"]
    args.append(str(dest))
    return args


def metadata_files(plan: dict[str, Any]) -> dict[str, str]:
    tags = plan.get("tags") or []
    if isinstance(tags, list):
        tag_text = ", ".join(str(tag) for tag in tags)
    else:
        tag_text = str(tags)
    script_lines = []
    for section in plan.get("sections") or []:
        script_lines.append(f"## {section.get('id')}: {section.get('heading')}\n{section.get('text')}\n")
    return {
        "title.txt": str(plan.get("title") or "Untitled video") + "\n",
        "description.txt": str(plan.get("description") or "") + "\n",
        "tags.txt": tag_text + "\n",
        "script.txt": "\n".join(script_lines),
    }
