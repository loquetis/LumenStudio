"""Script prompt, JSON repair, validation and retry. Schema follows VideoScope."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.S)


class ScriptError(ValueError):
    pass


def target_scene_count(length_seconds: float, scene_count: int | None = None) -> int:
    if scene_count and int(scene_count) > 0:
        return max(1, min(24, int(scene_count)))
    # About one scene every 8 seconds, kept inside a short-video range.
    return max(2, min(18, int(round(float(length_seconds) / 8.0))))


def build_script_prompt(params: dict[str, Any]) -> str:
    topic = str(params.get("topic") or "").strip()
    length = float(params.get("length_seconds") or 30)
    scenes = target_scene_count(length, params.get("scene_count"))
    words = target_word_count(length)
    style = params.get("style") or params.get("tone") or "clear and cinematic"
    music = "on" if params.get("music", True) else "off"
    return (
        f"Create a complete video plan as strict JSON for the topic: {topic!r}.\n"
        f"Target length: {length:.0f} seconds (~{words} spoken words).\n"
        f"Write EXACTLY {scenes} sections (one visual shot per section, numbered s01..s{scenes:02d}), "
        "each with its own distinct visual_prompt.\n"
        f"Style or tone: {style}. Aspect ratio: {params.get('aspect') or '16:9'}. Music: {music}.\n"
        "Return JSON with keys: title (<=100 chars), description, tags (list of 8-15 strings), "
        "narration (full spoken script), music_prompt, sections (list of "
        "{id, heading, text, visual_prompt, duration, on_screen_text, motion_prompt, shot_type}).\n"
        "duration is seconds for that scene. on_screen_text is a short caption or title card line. "
        "shot_type is 'clip' or 'still'. Keep narration clear and natural. "
        f"The narration must contain at least {int(words * 0.9)} words and about {words} words. "
        "Each section text must be one or more complete sentences that start with a capital letter "
        "and end with . ! or ?. Do not split a sentence across sections and do not start a section "
        "with a leftover fragment from the previous scene. "
        "Start outputting the JSON immediately."
    )


def target_word_count(length_seconds: float) -> int:
    return max(35, int(float(length_seconds) * 2.4))


def narration_words(plan: dict[str, Any]) -> int:
    text = str(plan.get("narration") or "")
    if not text:
        text = " ".join(str(section.get("text") or "") for section in plan.get("sections") or [])
    return len([word for word in text.split() if word])


def sentence_problem(text: str) -> str | None:
    cleaned = " ".join((text or "").split()).strip()
    if not cleaned:
        return "empty narration"
    if cleaned[0].islower():
        return "starts with a fragment"
    if cleaned[-1] not in ".!?":
        return "does not end with a complete sentence"
    return None


def _strip_reasoning(text: str) -> str:
    text = text or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "</think>" in text and "<think>" not in text:
        text = text.split("</think>", 1)[1]
    if "<think>" in text:
        head, tail = text.split("<think>", 1)
        text = head if "{" in head else (tail[tail.find("{") :] if "{" in tail else head)
    return text.strip()


def _extract_outer_object(text: str) -> str:
    start = text.find("{")
    if start < 0:
        raise ScriptError("No JSON object found in model output.")
    depth = 0
    in_str = esc = False
    for i in range(start, len(text)):
        char = text[i]
        if in_str:
            if esc:
                esc = False
            elif char == "\\":
                esc = True
            elif char == '"':
                in_str = False
            continue
        if char == '"':
            in_str = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return text[start:]


def _salvage_sections(text: str) -> dict[str, Any] | None:
    match = re.search(r'"sections"\s*:\s*\[', text)
    if not match:
        return None
    items: list[dict[str, Any]] = []
    cursor = match.end()
    while True:
        start = text.find("{", cursor)
        if start < 0:
            break
        blob = _extract_outer_object(text[start:])
        if not blob.endswith("}"):
            break
        try:
            item = json.loads(blob, strict=False)
        except json.JSONDecodeError:
            break
        if isinstance(item, dict):
            items.append(item)
        cursor = start + len(blob)
    if not items:
        return None
    plan: dict[str, Any] = {"sections": items}
    for key in ("title", "description", "yt_description", "narration", "music_prompt"):
        found = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % key, text[: match.start()])
        if found:
            try:
                plan[key] = json.loads('"' + found.group(1) + '"')
            except json.JSONDecodeError:
                plan[key] = found.group(1)
    return plan


def parse_llm_json(raw: str) -> dict[str, Any]:
    text = _strip_reasoning(raw)
    fence = _FENCE_RE.search(text)
    if fence and "{" in fence.group(1):
        text = fence.group(1)
    blob = _extract_outer_object(text)
    candidates = [blob, re.sub(r",\s*([\]}])", r"\1", blob)]
    errors: list[Exception] = []
    for candidate in candidates:
        try:
            data = json.loads(candidate, strict=False)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError as exc:
            errors.append(exc)
    salvaged = _salvage_sections(blob)
    if salvaged:
        return salvaged
    raise ScriptError(f"Could not parse JSON from model output: {errors[-1] if errors else 'empty'}")


def validate_plan(plan: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    params = params or {}
    if not isinstance(plan, dict):
        raise ScriptError("Script plan must be a JSON object.")
    sections = plan.get("sections") or plan.get("scenes") or []
    if not isinstance(sections, list) or not sections:
        raise ScriptError("Script plan needs a non-empty sections list.")
    cleaned = []
    narration_parts = []
    for index, raw in enumerate(sections, 1):
        if not isinstance(raw, dict):
            raise ScriptError(f"Section {index} is not an object.")
        text = str(raw.get("text") or raw.get("narration") or "").strip()
        visual = str(raw.get("visual_prompt") or raw.get("prompt") or "").strip()
        if not text or not visual:
            raise ScriptError(f"Section {index} needs narration text and a visual prompt.")
        problem = sentence_problem(text)
        if problem:
            raise ScriptError(f"Section {index} narration {problem}.")
        duration = raw.get("duration")
        try:
            seconds = float(duration) if duration not in (None, "") else max(2.0, len(text.split()) / 2.4)
        except (TypeError, ValueError) as exc:
            raise ScriptError(f"Section {index} duration is not a number.") from exc
        cleaned.append(
            {
                "id": str(raw.get("id") or f"s{index:02d}"),
                "heading": str(raw.get("heading") or f"Scene {index}"),
                "text": text,
                "visual_prompt": visual,
                "duration": max(1.0, seconds),
                "on_screen_text": str(raw.get("on_screen_text") or raw.get("heading") or ""),
                "motion_prompt": str(raw.get("motion_prompt") or "slow push in"),
                "shot_type": str(raw.get("shot_type") or "still"),
            }
        )
        narration_parts.append(text)
    tags = plan.get("tags") or plan.get("yt_tags") or []
    if isinstance(tags, str):
        tags = [part.strip() for part in tags.split(",") if part.strip()]
    title = str(plan.get("title") or params.get("topic") or "Untitled video").strip()[:100]
    description = str(plan.get("description") or plan.get("yt_description") or title).strip()
    narration = str(plan.get("narration") or " ".join(narration_parts)).strip()
    if not narration:
        raise ScriptError("Script plan needs a narration script.")
    return {
        "title": title,
        "description": description,
        "tags": [str(tag).strip() for tag in tags if str(tag).strip()],
        "narration": narration,
        "music_prompt": str(plan.get("music_prompt") or params.get("music_style") or "warm instrumental bed"),
        "sections": cleaned,
    }


def generate_plan(
    complete: Callable[[str], str],
    params: dict[str, Any],
    retries: int = 3,
) -> dict[str, Any]:
    prompt = build_script_prompt(params)
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            raw = complete(prompt)
            plan = validate_plan(parse_llm_json(raw), params)
            needed = target_word_count(float(params.get("length_seconds") or 30))
            if narration_words(plan) < int(needed * 0.9):
                raise ScriptError(
                    f"Narration has {narration_words(plan)} words; need about {needed} for the requested length."
                )
            return plan
        except Exception as exc:
            last_error = exc
            prompt = (
                build_script_prompt(params)
                + f"\nThe previous reply was unusable ({exc}). Rewrite the full JSON. "
                "Use complete sentences in every scene and meet the word count."
            )
    raise ScriptError(f"LLM script failed after {retries} attempts: {last_error}")


def fallback_plan(params: dict[str, Any]) -> dict[str, Any]:
    topic = str(params.get("topic") or "Untitled topic").strip()
    length = float(params.get("length_seconds") or 30)
    count = target_scene_count(length, params.get("scene_count"))
    each = max(2.0, length / count)
    sections = []
    for index in range(1, count + 1):
        sections.append(
            {
                "id": f"s{index:02d}",
                "heading": f"{topic} · {index}",
                "text": f"{topic[:1].upper() + topic[1:]} continues in scene {index} of {count}.",
                "visual_prompt": f"{params.get('style') or 'cinematic'} shot illustrating {topic}, scene {index}",
                "duration": each,
                "on_screen_text": topic,
                "motion_prompt": "slow push in",
                "shot_type": "still",
            }
        )
    return validate_plan(
        {
            "title": topic[:100],
            "description": f"A short video about {topic}.",
            "tags": [topic, "lumen studio", "auto video"],
            "narration": " ".join(section["text"] for section in sections),
            "music_prompt": params.get("music_style") or "warm instrumental bed",
            "sections": sections,
        },
        params,
    )
