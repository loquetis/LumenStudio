from pathlib import Path

from app.version import APP_NAME, __version__


def test_version_is_1_0_5():
    assert __version__ == "1.0.5"
    assert APP_NAME == "Lumen Studio"


def test_pyproject_matches_version():
    text = Path("pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.0.5"' in text
