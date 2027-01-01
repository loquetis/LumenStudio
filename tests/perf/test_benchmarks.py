import pytest

pytestmark = pytest.mark.gpu


def test_estimate_accuracy_placeholder(studio, request):
    if not request.config.getoption("--run-gpu"):
        pytest.skip("needs --run-gpu")
    est = studio.estimate("image", {"model": "flux2-klein", "width": 512, "height": 512, "steps": 4, "count": 1})
    job = studio.generate_image(model="flux2-klein", prompt="bench", width=512, height=512, steps=4, count=1, seed=1)
    result = studio.wait(job, timeout=300)
    assert result["status"] == "done"
    actual = result["elapsed_seconds"]
    if est["confidence"] == "measured":
        assert abs(actual - est["seconds"]) / max(est["seconds"], 1) < 0.5
