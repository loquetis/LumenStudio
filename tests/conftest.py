"""Shared fixtures: temp drives, fake clock, fake GPU, fake ComfyUI."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.clock import FakeClock
from app.db import Database
from app.estimator import Estimator
from app.gpu import FakeGPU
from app.logs import LogBus
from app.queue import JobQueue
from app.recycle import FakeRecycleBin
from app.registry import ModelRegistry
from app.studio import Studio
from app.yaml_sync import ExtraPathsSync
from tests.mocks.fake_comfy import start_fake_comfy


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--run-gpu", action="store_true", default=False, help="Run GPU smoke tests")
    parser.addoption("--run-live-comfy", action="store_true", default=False, help="Hit real ComfyUI on 8188")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "gpu: needs a real GPU and --run-gpu")
    config.addinivalue_line("markers", "e2e: Playwright UI tests")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-gpu"):
        return
    skip = pytest.mark.skip(reason="GPU tests need --run-gpu")
    for item in items:
        if "gpu" in item.keywords or "/gpu/" in str(item.fspath) or "\\gpu\\" in str(item.fspath):
            item.add_marker(skip)
        if "/perf/" in str(item.fspath) or "\\perf\\" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture
def tmp_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("LUMEN_DATA_DIR", str(data))
    return data


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def fake_gpu() -> FakeGPU:
    return FakeGPU()


@pytest.fixture
def db(tmp_data: Path) -> Database:
    return Database(tmp_data / "test.sqlite")


@pytest.fixture
def estimator(db: Database) -> Estimator:
    return Estimator(db)


@pytest.fixture
def logs(db: Database, clock: FakeClock, tmp_data: Path) -> LogBus:
    return LogBus(db, clock=clock, log_dir=tmp_data / "logs")


@pytest.fixture
def queue(db: Database, fake_gpu: FakeGPU, estimator: Estimator, logs: LogBus, clock: FakeClock) -> JobQueue:
    return JobQueue(db=db, gpu=fake_gpu, estimator=estimator, logs=logs, clock=clock, auto_start=False)


@pytest.fixture
def recycle_bin(tmp_path: Path) -> FakeRecycleBin:
    return FakeRecycleBin(tmp_path / "recycle")


@pytest.fixture
def fake_drive_e(tmp_path: Path) -> Path:
    # "E:" is a drive root on Windows, so use a drive_E folder that still maps to lumen_e_drive.
    drive = tmp_path / ("drive_E" if os.name == "nt" else "E:")
    drive.mkdir()
    return drive


@pytest.fixture
def fake_drive_d(tmp_path: Path) -> Path:
    drive = tmp_path / ("drive_D" if os.name == "nt" else "D:")
    drive.mkdir()
    return drive


@pytest.fixture
def comfy_yaml(tmp_path: Path) -> Path:
    path = tmp_path / "extra_model_paths.yaml"
    path.write_text(
        "# existing VideoStudio section\n"
        "videostudio_d_models:\n"
        "    base_path: D:/AI/Models\n"
        "    checkpoints: checkpoints\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def manager(db: Database, recycle_bin: FakeRecycleBin, comfy_yaml: Path) -> ModelRegistry:
    return ModelRegistry(db, recycle=recycle_bin, yaml_sync=ExtraPathsSync(comfy_yaml))


@pytest.fixture
def fake_model(tmp_path: Path, manager: ModelRegistry) -> object:
    path = tmp_path / "models" / "checkpoints" / "demo.safetensors"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"safetensors-fake-bytes-0123456789")
    registered = manager.register(path)
    from types import SimpleNamespace

    return SimpleNamespace(id=registered["id"], path=path)


@pytest.fixture
def fake_comfy():
    server, url = start_fake_comfy()
    yield url
    server.shutdown()


@pytest.fixture
def studio(tmp_data: Path, fake_gpu: FakeGPU, recycle_bin: FakeRecycleBin) -> Studio:
    inst = Studio(data_dir=tmp_data, mock=True, gpu=fake_gpu, recycle=recycle_bin)
    inst.start()
    yield inst
    inst.stop()


@pytest.fixture
def fake_venv(tmp_path: Path) -> Path:
    root = tmp_path / "venv"
    bindir = root / ("Scripts" if os.name == "nt" else "bin")
    bindir.mkdir(parents=True)
    if os.name == "nt":
        python = bindir / "python.cmd"
        python.write_text(f'@echo off\r\n"{sys.executable}" %*\r\n', encoding="utf-8")
    else:
        python = bindir / "python"
        python.write_text(f"#!/bin/sh\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
        python.chmod(python.stat().st_mode | stat.S_IEXEC)
    tts = Path(__file__).parent / "mocks" / "fake_tts.py"
    whisper = Path(__file__).parent / "mocks" / "fake_whisper.py"
    (root / "generate.py").write_text(tts.read_text(encoding="utf-8"), encoding="utf-8")
    (root / "transcribe.py").write_text(whisper.read_text(encoding="utf-8"), encoding="utf-8")
    return root


KLEIN_1MP = {"width": 1024, "height": 1024, "steps": 4, "count": 1}


@pytest.fixture
def klein_settings() -> dict:
    return dict(KLEIN_1MP)
