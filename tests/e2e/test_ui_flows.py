import time

import pytest

pytestmark = pytest.mark.e2e


def test_home_and_navigation(page):
    assert page.locator("text=Lumen Studio").first.is_visible()
    assert page.locator("#app-version").inner_text() == "1.0.3"
    page.locator('.nav[data-screen="autovideo"]').click()
    assert page.locator("h1", has_text="Auto Video").is_visible()
    page.locator('.nav[data-screen="image"]').click()
    assert page.locator("h1", has_text="Image").is_visible()
    page.locator('.nav[data-screen="models"]').click()
    assert page.locator("h1", has_text="Models").is_visible()
    page.locator('.nav[data-screen="queue"]').click()
    assert page.locator("h1", has_text="Queue").is_visible()
    page.locator('.nav[data-screen="settings"]').click()
    assert page.locator("h1", has_text="Settings").is_visible()


def test_generate_image_and_library(page):
    page.locator('.nav[data-screen="image"]').click()
    page.fill("#img-prompt", "a red cube")
    page.fill("#img-count", "1")
    page.click("#btn-generate-image")
    page.locator("h1", has_text="Queue").wait_for()
    deadline = time.time() + 20
    while time.time() < deadline:
        body = page.locator("#job-list").inner_text()
        if "done" in body.lower() or "took" in body.lower():
            break
        time.sleep(0.3)
    page.locator('.nav[data-screen="library"]').click()
    page.locator("h1", has_text="Library").wait_for()
    assert page.locator("text=a red cube").count() >= 1 or page.locator(".card").count() >= 1


def test_queue_cancel_and_logs(page):
    page.locator('.nav[data-screen="video"]').click()
    page.click("#btn-generate-video")
    page.locator("h1", has_text="Queue").wait_for()
    cancel = page.locator("[data-cancel]").first
    if cancel.count():
        cancel.click()
    page.locator('.nav[data-screen="logs"]').click()
    assert page.locator("#live-log").is_visible()
    page.locator('[data-log-source="app"]').click()
    assert page.locator("#live-log").inner_text() != ""


def test_command_palette_and_theme(page):
    page.keyboard.press("Control+K")
    page.locator("#palette-input").fill("Settings")
    page.locator("#palette-input").press("Enter")
    page.locator("h1", has_text="Settings").wait_for()
    page.select_option("#set-theme", "light")
    page.click("#btn-save-settings")
    page.wait_for_function("document.documentElement.dataset.theme === 'light'")
    assert page.locator("html").get_attribute("data-theme") == "light"


def test_log_appears_quickly(page):
    page.locator('.nav[data-screen="logs"]').click()
    start = time.time()
    page.locator("#live-log").wait_for()
    assert time.time() - start < 2
