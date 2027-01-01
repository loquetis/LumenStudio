from app.logs import LogBus, parse_engine_line, redact


def test_parse_and_filter(logs: LogBus):
    logs.ingest_raw("comfy loaded model", default_source="comfy", job_id=7)
    logs.emit("hello", source="app", job_id=7)
    logs.emit("warn something", source="gpu", level="warning")
    comfy = logs.lines(source="comfy")
    assert len(comfy) == 1
    assert comfy[0]["job_id"] == 7
    warnings = logs.lines(level="warning")
    assert warnings[0]["source"] == "gpu"


def test_export_matches_filter_and_redacts(logs: LogBus):
    logs.emit("token=super-secret-value", source="app")
    logs.emit("visible line", source="comfy")
    text = logs.export(source="app")
    assert "visible line" not in text
    assert "super-secret-value" not in text
    assert "[redacted]" in text


def test_parse_engine_line_levels():
    source, level, message = parse_engine_line("ERROR cuda oom")
    assert level == "error"
    assert "oom" in message


def test_redact_webhook():
    assert "hooks.slack" not in redact("see https://hooks.slack.com/services/abc")


def test_order_preserved(logs: LogBus):
    for i in range(5):
        logs.emit(f"line {i}", source="ffmpeg")
    messages = [ln["message"] for ln in logs.lines(source="ffmpeg")]
    assert messages == [f"line {i}" for i in range(5)]
