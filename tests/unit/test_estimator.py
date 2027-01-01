from tests.conftest import KLEIN_1MP


def test_estimate_uses_prior_before_any_runs(estimator):
    est = estimator.estimate("image", model="flux2-klein", width=1024, height=1024, steps=4, count=1)
    assert 24 <= est.seconds <= 34  # 1.0.2 Klein prior, scaled from the 768 / 19.2 s measurement
    assert est.confidence == "rough"


def test_estimate_learns_from_finished_jobs(estimator):
    for actual in (30, 31, 29, 30):
        estimator.record("image", model="flux2-klein", settings=KLEIN_1MP, seconds=actual)
    est = estimator.estimate("image", model="flux2-klein", **KLEIN_1MP)
    assert abs(est.seconds - 30) < 2
    assert est.confidence == "measured"


def test_failed_jobs_are_ignored(estimator):
    estimator.record("image", model="flux2-klein", settings=KLEIN_1MP, seconds=90, status="failed")
    estimator.record("image", model="flux2-klein", settings=KLEIN_1MP, seconds=80, status="cancelled")
    est = estimator.estimate("image", model="flux2-klein", **KLEIN_1MP)
    assert est.confidence == "rough"


def test_remaining_never_zero_or_negative(estimator):
    assert estimator.remaining(10, 50, 0.2) > 0
    assert estimator.remaining(10, 9, 0.99) > 0


def test_framepack_scales_with_length(estimator):
    short = estimator.estimate("video", model="framepack", length=1, frames=30, fps=30)
    long = estimator.estimate("video", model="framepack", length=6, frames=180, fps=30)
    assert long.seconds > short.seconds
    assert 16 * 60 <= long.seconds <= 22 * 60


def test_voice_priors(estimator):
    f5 = estimator.estimate("voice", model="f5-tts", length=60)
    vox = estimator.estimate("voice", model="voxcpm2", length=60)
    qwen = estimator.estimate("voice", model="qwen3-tts", length=60)
    assert 50 <= f5.seconds <= 80
    assert vox.seconds > f5.seconds
    assert qwen.seconds > vox.seconds
