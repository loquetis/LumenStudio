"""Regression tests for the 1.0.5 Auto Video and viewer fixes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.autovideo.assembly import caption_force_style, mux_command
from app.autovideo.script import ScriptError, generate_plan, validate_plan
from app.autovideo.timing import captions_for_scenes, fit_to_target
from app.proc import normalize_progress_line
from tests.mocks.fake_llm import PLAN


def test_short_script_is_reprompted_until_word_count_is_met():
    short = dict(PLAN)
    short["narration"] = "Too short."
    short["sections"] = [
        {"id": "s01", "heading": "One", "text": "Too short.", "visual_prompt": "a cube", "duration": 2},
        {"id": "s02", "heading": "Two", "text": "Still short.", "visual_prompt": "a cube glowing", "duration": 2},
    ]
    replies = [json.dumps(short), json.dumps(PLAN)]

    def complete(_prompt: str) -> str:
        return replies.pop(0)

    plan = generate_plan(complete, {"topic": "cubes", "length_seconds": 16, "scene_count": 2}, retries=3)
    assert plan["title"] == PLAN["title"]
    assert replies == []


def test_scene_fragment_is_rejected():
    bad = {
        "title": "Camp",
        "sections": [
            {"text": "The fire is ready.", "visual_prompt": "a campfire"},
            {"text": "for a campfire gather wood", "visual_prompt": "wood pile"},
        ],
    }
    with pytest.raises(ScriptError):
        validate_plan(bad)


def test_timeline_fit_and_scene_captions_stay_inside_scenes():
    fitted = fit_to_target([4.0, 4.0, 4.0, 7.3], 30)
    assert abs(sum(fitted) - 30) < 0.05
    sections = [
        {"id": "s01", "text": "The first scene speaks clearly."},
        {"id": "s02", "text": "The second scene answers fully."},
    ]
    cues = captions_for_scenes(sections, [4.0, 4.0])
    assert cues
    assert all(cue["end"] <= 4.01 for cue in cues if cue["scene"] == "s01")
    assert all(cue["start"] >= 3.99 for cue in cues if cue["scene"] == "s02")


def test_caption_style_is_high_contrast(tmp_path):
    style = caption_force_style(720)
    assert "PrimaryColour=&H00FFFFFF" in style
    assert "OutlineColour=&H00000000" in style
    assert "Bold=1" in style
    cmd = mux_command(tmp_path / "v.mp4", tmp_path / "a.wav", tmp_path / "o.mp4", tmp_path / "c.srt", height=720, duration=30)
    joined = " ".join(cmd)
    assert "force_style=" in joined
    assert "-shortest" not in cmd


def test_tqdm_mojibake_becomes_progress():
    assert normalize_progress_line(" 45%|████| 9/20 [00:03<00:04, 2.1it/s]") == "progress 45%"
    assert normalize_progress_line("hello") == "hello"


def test_autovideo_children_record_time_and_register_plan(studio):
    job = studio.start_autovideo(
        topic="timed cubes",
        length_seconds=16,
        scene_count=2,
        fully_automatic=True,
        music=False,
        captions=True,
    )
    done = studio.wait(job, timeout=50)
    assert done["status"] == "done", done.get("error")
    children = [item for item in studio.queue.list_jobs() if item.get("parent_id") == job["id"]]
    assert children
    assert all(float(child.get("elapsed_seconds") or 0) > 0 for child in children)
    assert all(float(child.get("estimate_seconds") or 0) != float(done.get("estimate_seconds") or 0) / 6 for child in children)
    paths = studio.registered_asset_paths()
    assert any(path.endswith("plan.json") for path in paths)
    assert any(path.endswith(".png") and "scenes" in path for path in paths)
    video = Path(done["output_paths"][0])
    duration = studio.ffmpeg.duration(video)
    assert 16 * 0.9 <= duration <= 16 * 1.1 + 0.4
    assets = studio.list_assets()
    auto = [asset for asset in assets if asset.get("model") == "Auto Video"]
    assert auto
    assert all(asset.get("label") for asset in auto)
    assert all(asset.get("model") != "kenburns" for asset in assets)
