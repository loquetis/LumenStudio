"""Scene timing math for Topic to Video assembly."""

from __future__ import annotations

from typing import Any


def scene_durations(sections: list[dict[str, Any]], measured: dict[str, float] | None = None) -> list[float]:
    measured = measured or {}
    durations = []
    for index, section in enumerate(sections, 1):
        sid = str(section.get("id") or f"s{index:02d}")
        if sid in measured and measured[sid] > 0:
            durations.append(float(measured[sid]))
            continue
        planned = float(section.get("duration") or 0)
        words = len(str(section.get("text") or "").split())
        spoken = max(1.5, words / 2.4) if words else 2.0
        durations.append(max(1.5, planned or spoken))
    return durations


def timeline(sections: list[dict[str, Any]], measured: dict[str, float] | None = None) -> list[dict[str, Any]]:
    cursor = 0.0
    rows = []
    for section, duration in zip(sections, scene_durations(sections, measured)):
        rows.append({"id": section.get("id"), "start": round(cursor, 3), "duration": round(duration, 3), "end": round(cursor + duration, 3)})
        cursor += duration
    return rows


def total_duration(sections: list[dict[str, Any]], measured: dict[str, float] | None = None) -> float:
    return round(sum(scene_durations(sections, measured)), 3)


def fit_to_target(durations: list[float], target_seconds: float, tolerance: float = 0.10) -> list[float]:
    """Extend scene holds, or trim them, so the cut lands within ±10% of the request."""
    if not durations:
        return []
    current = sum(durations)
    target = float(target_seconds or 0)
    if current <= 0 or target <= 0:
        return [round(float(value), 3) for value in durations]
    low = target * (1.0 - tolerance)
    high = target * (1.0 + tolerance)
    if low <= current <= high:
        return [round(float(value), 3) for value in durations]
    scale = target / current
    fitted = [max(1.5, float(value) * scale) for value in durations]
    drift = target - sum(fitted)
    fitted[-1] = max(1.5, fitted[-1] + drift)
    return [round(value, 3) for value in fitted]


def srt_timestamp(seconds: float) -> str:
    millis = int(round(max(0.0, seconds) * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def captions_from_words(words: list[dict[str, Any]], max_chars: int = 42) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    bucket: list[dict[str, Any]] = []

    def flush() -> None:
        if not bucket:
            return
        cues.append(
            {
                "start": float(bucket[0]["start"]),
                "end": float(bucket[-1]["end"]),
                "text": " ".join(str(item["word"]).strip() for item in bucket).strip(),
            }
        )
        bucket.clear()

    for item in words:
        word = str(item.get("word") or "").strip()
        if not word:
            continue
        trial = (" ".join(str(part["word"]) for part in bucket) + " " + word).strip()
        if bucket and len(trial) > max_chars:
            flush()
        bucket.append({"word": word, "start": float(item.get("start") or 0), "end": float(item.get("end") or 0)})
    flush()
    return cues


def write_srt(cues: list[dict[str, Any]]) -> str:
    lines = []
    for index, cue in enumerate(cues, 1):
        lines.append(str(index))
        lines.append(f"{srt_timestamp(float(cue['start']))} --> {srt_timestamp(float(cue['end']))}")
        lines.append(str(cue.get("text") or ""))
        lines.append("")
    return "\n".join(lines)


def captions_for_scenes(
    sections: list[dict[str, Any]],
    durations: list[float],
    max_chars: int = 42,
) -> list[dict[str, Any]]:
    """Build caption cues that stay inside one scene."""
    cues: list[dict[str, Any]] = []
    cursor = 0.0
    for section, duration in zip(sections, durations):
        words = even_word_timings(str(section.get("text") or ""), float(duration))
        for cue in captions_from_words(words, max_chars=max_chars):
            cues.append(
                {
                    "start": round(cursor + float(cue["start"]), 3),
                    "end": round(min(cursor + float(duration), cursor + float(cue["end"])), 3),
                    "text": cue["text"],
                    "scene": section.get("id"),
                }
            )
        cursor += float(duration)
    return cues


def even_word_timings(text: str, duration: float) -> list[dict[str, Any]]:
    words = [word for word in text.split() if word]
    if not words:
        return []
    step = max(0.05, float(duration) / len(words))
    out = []
    for index, word in enumerate(words):
        start = index * step
        out.append({"word": word, "start": start, "end": start + step})
    return out
