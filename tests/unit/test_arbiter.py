from app.arbiter import GpuArbiter
from app.gpu import FakeGPU


def test_unload_order_before_comfy():
    gpu = FakeGPU()
    seen = []
    arbiter = GpuArbiter(
        gpu,
        unloaders={
            "lmstudio": lambda: seen.append("lmstudio"),
            "comfy": lambda: seen.append("comfy"),
        },
    )
    arbiter.current_engine = "lmstudio"
    arbiter.prepare("comfy", "1")
    assert "lmstudio" in seen
    assert gpu.owner == "1"
    arbiter.release("1")
    assert gpu.owner is None


def test_cleanup_on_failure_path():
    gpu = FakeGPU()
    arbiter = GpuArbiter(gpu, unloaders={"comfy": lambda: None})
    arbiter.prepare("comfy", "9")
    arbiter.release("9")
    assert gpu.owner is None
    assert any(item.startswith("release") for item in arbiter.history)


def test_low_vram_note_when_short():
    gpu = FakeGPU(total_mb=8192, used_mb=7000)
    arbiter = GpuArbiter(gpu)
    result = arbiter.prepare("voice", "2", vram_needed_gb=7.8, low_vram=False, model="f5-tts")
    assert result["warning"] is None
    assert result["note"]
    assert "can still run" in result["note"]
    arbiter.release("2")
