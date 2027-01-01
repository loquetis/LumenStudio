"""Capture polished UI screenshots with demo data."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
SCREENS = [
    ("home", "home"),
    ("image", "image"),
    ("video", "video"),
    ("autovideo", "autovideo"),
    ("music", "music"),
    ("models", "models"),
    ("queue", "queue"),
    ("settings", "settings"),
    ("library", "library"),
    ("projects", "projects"),
]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data = ROOT / ".lumen-demo-shots"
    if data.exists():
        import shutil

        shutil.rmtree(data)
    data.mkdir()
    port = free_port()
    env = os.environ.copy()
    env["LUMEN_DATA_DIR"] = str(data)
    proc = subprocess.Popen(
        [sys.executable, "-m", "app", "--headless", "--demo", "--port", str(port), "--data-dir", str(data)],
        cwd=str(ROOT),
        env=env,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                httpx.get(url + "/api/health", timeout=0.4)
                break
            except Exception:
                time.sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(400)
            for screen, name in SCREENS:
                page.locator(f'.nav[data-screen="{screen}"]').click()
                page.wait_for_timeout(350)
                if screen == "image":
                    page.locator("#img-advanced").evaluate("el => el.open = true")
                    page.wait_for_timeout(150)
                dest = OUT / f"{name}.png"
                page.screenshot(path=str(dest), full_page=False)
                print(dest)
            # light theme home
            page.locator('.nav[data-screen="settings"]').click()
            page.select_option("#set-theme", "light")
            page.click("#btn-save-settings")
            page.locator('.nav[data-screen="home"]').click()
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / "home-light.png"), full_page=False)
            page.locator('.nav[data-screen="library"]').click()
            page.wait_for_timeout(300)
            card = page.locator("[data-view]").first
            if card.count():
                card.click()
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / "viewer.png"), full_page=False)
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
