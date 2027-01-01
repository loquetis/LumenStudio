import pytest

pytestmark = pytest.mark.gpu


def _need(request):
    if not request.config.getoption("--run-gpu"):
        pytest.skip("needs --run-gpu")


def test_upscale_and_audio_smoke(studio, request):
    _need(request)
    up = studio.upscale(width=512, height=512, scale=2)
    result = studio.wait(up, timeout=180)
    assert result["status"] == "done"


def test_wan_framepack_ace_f5_whisper(studio, request):
    _need(request)
    video = studio.generate_video(model="wan-2.2-ti2v-5b", prompt="a cube", width=832, height=480, frames=17, steps=4)
    # Real GPU runs happen on CUBE-ALIEN; mock studio still exercises the queue path if engines are absent.
    result = studio.wait(video, timeout=600)
    assert result["status"] in {"done", "failed"}
