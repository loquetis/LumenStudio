from pathlib import Path

import pytest
from PIL import Image, ImageChops

pytestmark = pytest.mark.e2e

SCREENS = ["home", "image", "video", "music", "models", "queue", "settings"]
BASE = Path(__file__).parent / "baselines"


def _diff_ratio(a: Image.Image, b: Image.Image) -> float:
    a = a.convert("RGB").resize((640, 400))
    b = b.convert("RGB").resize((640, 400))
    diff = ImageChops.difference(a, b)
    hist = diff.histogram()
    sq = sum(value * ((idx % 256) ** 2) for idx, value in enumerate(hist))
    rms = (sq / float(a.size[0] * a.size[1] * 3)) ** 0.5
    return rms


@pytest.mark.parametrize("screen", SCREENS)
def test_screen_baseline(page, screen, tmp_path):
    page.locator(f'.nav[data-screen="{screen}"]').click()
    page.wait_for_timeout(250)
    shot = tmp_path / f"{screen}.png"
    page.screenshot(path=str(shot), full_page=True)
    BASE.mkdir(parents=True, exist_ok=True)
    baseline = BASE / f"{screen}-dark.png"
    if not baseline.exists():
        baseline.write_bytes(shot.read_bytes())
        pytest.skip("baseline created; re-run to compare")
    ratio = _diff_ratio(Image.open(shot), Image.open(baseline))
    assert ratio < 18, f"{screen} drifted from baseline (rms {ratio:.2f})"
