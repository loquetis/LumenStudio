import pytest
from PIL import Image

pytestmark = pytest.mark.gpu


def test_klein_small_render(studio, request):
    if not request.config.getoption("--run-gpu"):
        pytest.skip("needs --run-gpu")
    job = studio.generate_image(model="flux2-klein", prompt="a red cube", width=512, height=512, steps=4, seed=1)
    result = studio.wait(job, timeout=300)
    assert result["status"] == "done"
    assert Image.open(result["output"]).size[0] >= 512
    assert result["elapsed_seconds"] > 0
    if studio.gpu.sample().available:
        assert studio.gpu.free_vram_mb() > 1000
