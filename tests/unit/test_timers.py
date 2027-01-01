from app.timers import JobTimer, format_hms


def test_elapsed_uses_fake_clock(clock):
    timer = JobTimer("1", clock)
    timer.start()
    clock.advance(5)
    assert timer.elapsed() == 5
    clock.advance(2.5)
    assert timer.elapsed() == 7.5


def test_elapsed_never_goes_backwards(clock):
    timer = JobTimer("1", clock)
    timer.start()
    clock.advance(4)
    first = timer.elapsed()
    clock.advance(-1)  # FakeClock allows a rewind; timer must not go backwards
    assert timer.elapsed() >= first


def test_pause_stops_elapsed(clock):
    timer = JobTimer("1", clock)
    timer.start()
    clock.advance(3)
    timer.pause()
    clock.advance(10)
    assert timer.elapsed() == 3
    timer.resume()
    clock.advance(2)
    assert timer.elapsed() == 5


def test_load_vs_generate(clock):
    timer = JobTimer("1", clock)
    timer.start()
    timer.start_stage("load")
    clock.advance(4)
    assert timer.stop_stage("load") == 4
    timer.start_stage("generate")
    clock.advance(6)
    assert timer.stop_stage("generate") == 6
    snap = timer.snapshot()
    assert snap["load_seconds"] == 4
    assert snap["generate_seconds"] == 6


def test_format_hms():
    assert format_hms(65) == "01:05"
    assert format_hms(3661) == "1:01:01"
