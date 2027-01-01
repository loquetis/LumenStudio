"""Unit tests for Topic to Video script parsing, timing, ffmpeg commands and resume."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.autovideo.assembly import duck_mix_filter, frame_size, ken_burns_command, mix_command, mux_command
from app.autovideo.script import ScriptError, fallback_plan, generate_plan, parse_llm_json, validate_plan
from app.autovideo.timing import captions_from_words, fit_to_target, scene_durations, srt_timestamp, total_duration, write_srt
from tests.mocks.fake_llm import PLAN


def test_parse_fenced_and_thinking_json():
    raw = "<think>plan it</think>\n```json\n" + json.dumps(PLAN) + "\n```"
    parsed = parse_llm_json(raw)
    assert parsed["title"] == PLAN["title"]
    plan = validate_plan(parsed)
    assert len(plan["sections"]) == 2
    assert plan["sections"][0]["on_screen_text"] == "Rain"


def test_malformed_json_is_retried_then_succeeds():
    replies = ["not json at all", json.dumps(PLAN)]

    def complete(_prompt: str) -> str:
        return replies.pop(0)

    plan = generate_plan(complete, {"topic": "cubes", "length_seconds": 20}, retries=3)
    assert plan["title"] == PLAN["title"]
    assert replies == []


def test_malformed_json_fails_after_retries():
    def complete(_prompt: str) -> str:
        return "still not json"

    with pytest.raises(ScriptError):
        generate_plan(complete, {"topic": "cubes"}, retries=2)


def test_validate_rejects_missing_visual_prompt():
    bad = {"title": "x", "sections": [{"text": "hello", "visual_prompt": ""}]}
    with pytest.raises(ScriptError):
        validate_plan(bad)


def test_scene_timing_prefers_measured_narration():
    sections = fallback_plan({"topic": "bread", "length_seconds": 24, "scene_count": 3})["sections"]
    measured = {sections[0]["id"]: 4.5}
    durations = scene_durations(sections, measured)
    assert durations[0] == 4.5
    assert total_duration(sections, measured) == pytest.approx(sum(durations))
    fitted = fit_to_target([10, 10], 30)
    assert fitted == [15.0, 15.0]
    assert srt_timestamp(65.5) == "00:01:05,500"
    cues = captions_from_words(
        [{"word": "hello", "start": 0, "end": 0.4}, {"word": "there", "start": 0.4, "end": 0.8}],
        max_chars=8,
    )
    assert "hello" in write_srt(cues)


def test_ffmpeg_command_builders(tmp_path):
    still = tmp_path / "still.png"
    dest = tmp_path / "shot.mp4"
    cmd = ken_burns_command(still, dest, 2.5, 1280, 720)
    assert "-loop" in cmd and "zoompan" in " ".join(cmd)
    assert frame_size("9:16", "1080p") == (1080, 1920)
    mix = mix_command(tmp_path / "n.wav", tmp_path / "m.wav", tmp_path / "out.wav")
    assert "sidechaincompress" in " ".join(mix)
    assert "loudnorm=I=-14.0:TP=-1.0" in duck_mix_filter()
    mux = mux_command(tmp_path / "v.mp4", tmp_path / "a.wav", tmp_path / "final.mp4", tmp_path / "c.srt")
    assert any("subtitles=" in part for part in mux)


def test_pipeline_resume_skips_finished_script(studio):
    job = studio.start_autovideo(topic="resume cubes", length_seconds=16, scene_count=2, fully_automatic=True, music=False, captions=True)
    done = studio.wait(job, timeout=40)
    assert done["status"] == "done", done.get("error")
    video = Path(done["output_paths"][0])
    assert video.is_file() and video.stat().st_size > 1000
    state = studio.autovideo_state(job["id"])
    assert "assemble" in state["done"]
    # A retry must keep the finished script and video stages.
    studio.retry_autovideo(job["id"])
    again = studio.wait(job, timeout=40)
    assert again["status"] == "done"
    assert Path(again["output_paths"][0]).is_file()
