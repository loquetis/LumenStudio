from pathlib import Path

from app.version import APP_NAME, __version__


def test_version_is_2_0_1():
    assert __version__ == "2.0.1"
    assert Path("VERSION").read_text(encoding="utf-8").strip() == "2.0.1"
    assert APP_NAME == "Lumen Studio"


def test_pyproject_matches_version():
    text = Path("pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "2.0.1"' in text
