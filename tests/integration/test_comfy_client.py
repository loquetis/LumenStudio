import pytest

from app.engines.comfy import ComfyClient, ComfyError
from app.workflows import check_against_object_info, fill_workflow
from tests.mocks.fake_comfy import OBJECT_INFO, STATE


def test_submit_progress_and_history(fake_comfy):
    client = ComfyClient(fake_comfy)
    assert client.reachable()
    stats = client.system_stats()
    assert "devices" in stats
    workflow = fill_workflow("image", "flux2-klein", {"prompt": "a red cube", "width": 512, "height": 512, "steps": 4, "seed": 1})
    prompt_id = client.submit(workflow)
    result = client.wait(prompt_id, timeout=5)
    assert result["outputs"]
    hist = client.history(prompt_id)
    assert prompt_id in hist or hist.get("outputs")


def test_submit_error(fake_comfy):
    STATE.fail_next = True
    client = ComfyClient(fake_comfy)
    with pytest.raises(ComfyError):
        client.submit({"1": {"class_type": "SaveImage", "inputs": {}}})


def test_interrupt(fake_comfy):
    client = ComfyClient(fake_comfy)
    client.interrupt()
    assert STATE.interrupted is True


def test_templates_match_object_info():
    workflow = fill_workflow("image", "flux2-klein", {"prompt": "x", "width": 512, "height": 512, "steps": 4})
    problems = check_against_object_info(workflow, OBJECT_INFO)
    assert problems == []
    assert workflow["70"]["class_type"] == "UNETLoader"
    assert workflow["71"]["inputs"]["type"] == "flux2"


def test_queue_endpoint(fake_comfy):
    client = ComfyClient(fake_comfy)
    data = client.queue()
    assert "queue_pending" in data
