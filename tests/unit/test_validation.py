import pytest

from app.validation import (
    ValidationError,
    clamp_music_length,
    snap_size,
    validate_image_settings,
    wan_frame_count,
)


def test_snap_multiples_of_32():
    assert snap_size(1000, 1000) == (992, 992)
    assert snap_size(1024, 768) == (1024, 768)


def test_wan_frames_are_4n_plus_1():
    assert wan_frame_count(48) == 49
    assert wan_frame_count(17) == 17
    assert (wan_frame_count(50) - 1) % 4 == 0


def test_music_length_limits():
    assert clamp_music_length("ace-step-1.5-turbo", 200) == 180
    assert clamp_music_length("stable-audio-open", 90) == 47
    with pytest.raises(ValidationError):
        clamp_music_length("ace-step", 0)


def test_image_count_clamped():
    out = validate_image_settings({"width": 800, "height": 800, "count": 99})
    assert out["count"] == 12
    assert out["width"] % 32 == 0
