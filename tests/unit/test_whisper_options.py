from app.studio import Studio


def test_whisper_command_uses_job_model_and_language(tmp_path, monkeypatch):
    studio = Studio(data_dir=tmp_path / "data", mock=True)
    audio = tmp_path / "clip.wav"
    audio.write_bytes(b"RIFF")
    captured = {}

    class FakeStdout:
        def read(self, _size):
            return ""

    class FakeProc:
        stdout = FakeStdout()
        returncode = 1

        def wait(self):
            return 1

    def fake_popen(cmd, **kwargs):
        captured["cmd"] = cmd
        return FakeProc()

    script = tmp_path / "transcribe.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setattr("app.paths.transcribe_script_path", lambda explicit=None: script)
    monkeypatch.setattr("app.engines.venv_runner.venv_python", lambda venv: tmp_path / "python")
    monkeypatch.setattr("app.studio.venv_python", lambda venv: tmp_path / "python")
    monkeypatch.setattr("app.proc.popen", fake_popen)
    studio.settings.set("whisper_venv", str(tmp_path))
    try:
        studio._run_whisper(studio.queue, {"id": 3, "settings": {"path": str(audio), "model": "medium", "language": "fr"}})
    except RuntimeError:
        pass
    cmd = [str(part) for part in captured.get("cmd") or []]
    assert "medium" in cmd
    assert "fr" in cmd
    studio.stop()
