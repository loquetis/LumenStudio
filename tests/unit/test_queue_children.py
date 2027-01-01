from app.queue import gpu_job


def test_failed_parent_blocks_queued_children(queue):
    parent = queue.add(gpu_job("autovideo", title="Auto"))
    child = queue.add({"kind": "autovideo-image", "title": "scene", "gpu": False, "settings": {}, "parent_id": parent})
    queue.tick()
    queue.fail(parent, "scene failed")
    assert queue.state(parent) == "failed"
    assert queue.state(child) == "blocked"
    assert queue.snapshot()["queued_count"] == 0


def test_retry_requeues_blocked_children(queue):
    parent = queue.add(gpu_job("autovideo", title="Auto"))
    child = queue.add({"kind": "autovideo-image", "title": "scene", "gpu": False, "settings": {}, "parent_id": parent})
    queue.fail(parent, "boom")
    queue.requeue_blocked_children(parent)
    assert queue.state(child) == "queued"
