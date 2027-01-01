from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session")
def ui_server(tmp_path_factory):
    data = tmp_path_factory.mktemp("ui-data")
    port = _free_port()
    env = os.environ.copy()
    env["LUMEN_DATA_DIR"] = str(data)
    proc = subprocess.Popen(
        [sys.executable, "-m", "app", "--headless", "--mock", "--port", str(port), "--data-dir", str(data)],
        cwd=str(ROOT),
        env=env,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            httpx.get(url + "/api/health", timeout=0.4)
            break
        except Exception:
            time.sleep(0.1)
    else:
        proc.kill()
        raise RuntimeError("UI server failed to start")
    yield url
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture
def page(ui_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.goto(ui_server, wait_until="networkidle")
        yield page
        context.close()
        browser.close()
