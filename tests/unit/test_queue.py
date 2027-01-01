from app.queue import gpu_job


def test_only_one_gpu_job_runs_at_a_time(queue, fake_gpu):
    a = queue.add(gpu_job("klein"))
    b = queue.add(gpu_job("wan22"))
    queue.tick()
    assert queue.state(a) == "running"
    assert queue.state(b) == "queued"
    assert fake_gpu.max_concurrent_owners == 1


def test_cancel_releases_gpu(queue, fake_gpu):
    job = queue.add(gpu_job("framepack"))
    queue.tick()
    queue.cancel(job)
    assert queue.state(job) == "cancelled"
    assert fake_gpu.owner is None


def test_pause_and_reorder(queue):
    a = queue.add(gpu_job("klein", title="a"))
    b = queue.add(gpu_job("wan22", title="b"))
    queue.reorder([b, a])
    queue.tick()
    assert queue.state(b) == "running"
    queue.pause()
    assert queue.paused is True
    queue.resume()
    assert queue.paused is False


def test_retry_creates_new_job(queue):
    job = queue.add(gpu_job("klein"))
    queue.tick()
    queue.fail(job, "boom")
    new_id = queue.retry(job)
    assert new_id != job
    assert queue.state(new_id) == "queued"


def test_cpu_job_can_queue(queue):
    job = queue.add({"kind": "ffmpeg", "title": "mux", "gpu": False, "settings": {}})
    queue.tick()
    assert queue.state(job) == "running"


def test_recovery_requeues_running_jobs(db, fake_gpu, estimator, logs, clock):
    from app.queue import JobQueue

    q1 = JobQueue(db=db, gpu=fake_gpu, estimator=estimator, logs=logs, clock=clock)
    job = q1.add(gpu_job("klein"))
    q1.tick()
    assert q1.state(job) == "running"
    q2 = JobQueue(db=db, gpu=fake_gpu, estimator=estimator, logs=logs, clock=clock)
    assert q2.state(job) == "queued"
