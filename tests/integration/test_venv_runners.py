
import pytest

from app.engines.venv_runner import VenvRunner, VenvRunnerError, parse_progress


def test_fake_tts_writes_wav(fake_venv, tmp_path):
    out = tmp_path / "voice.wav"
    lines = []
    runner = VenvRunner(fake_venv, timeout=20)
    runner.run("generate.py", ["--text", "hello", "--out", str(out)], on_line=lines.append)
    assert out.exists()
    assert out.stat().st_size > 44
    assert any("progress" in ln.lower() or "chunk" in ln.lower() for ln in lines)


def test_fake_whisper_transcript(fake_venv, tmp_path):
    audio = tmp_path / "in.wav"
    audio.write_bytes(b"RIFF")
    out = tmp_path / "t.txt"
    runner = VenvRunner(fake_venv, timeout=20)
    runner.run("transcribe.py", ["--audio", str(audio), "--out", str(out)])
    assert "red cube" in out.read_text(encoding="utf-8")


def test_tts_error(fake_venv, tmp_path):
    runner = VenvRunner(fake_venv, timeout=20)
    with pytest.raises(VenvRunnerError):
        runner.run("generate.py", ["--out", str(tmp_path / "x.wav"), "--fail"])


def test_parse_progress():
    assert parse_progress("progress 50%") == 0.5
    assert parse_progress("chunk 2/4") == 0.5
    assert parse_progress("hello") is None


def test_missing_venv(tmp_path):
    with pytest.raises(VenvRunnerError):
        VenvRunner(tmp_path / "nope").run("generate.py", [])
