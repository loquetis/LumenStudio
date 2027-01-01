import time

import pytest

pytestmark = pytest.mark.e2e


def test_home_and_navigation(page):
    assert page.locator("text=Lumen Studio").first.is_visible()
    assert page.locator("#app-version").inner_text() == "1.0.4"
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


def _wait_job(page, job_id):
    deadline = time.time() + 25
    while time.time() < deadline:
        status = page.evaluate(
            """async (id) => {
              const jobs = await (await fetch('/api/jobs')).json();
              const job = (jobs.jobs || []).find((item) => item.id === id);
              return job ? job.status : '';
            }""",
            job_id,
        )
        if status in {"done", "failed", "cancelled"}:
            return status
        time.sleep(0.2)
    return "timeout"


def _generate(page, route, payload):
    return page.evaluate(
        """async ({route, payload}) => {
          const res = await fetch(route, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
          return await res.json();
        }""",
        {"route": route, "payload": payload},
    )


def test_output_viewer_opens_for_each_media_kind(page):
    image = _generate(page, "/api/generate/image", {"prompt": "viewer cube", "model": "flux2-klein", "width": 512, "height": 512, "steps": 4, "count": 1})
    video = _generate(page, "/api/generate/video", {"prompt": "viewer clip", "model": "wan-2.2-ti2v-5b", "frames": 9, "width": 320, "height": 240, "steps": 4})
    audio = _generate(page, "/api/generate/music", {"prompt": "viewer beat", "description": "viewer beat", "model": "ace-step-1.5-turbo", "length": 8, "takes": 1})
    text = _generate(page, "/api/generate/transcribe", {"path": "clip.wav", "model": "whisper-small"})
    for job in (image, video, audio, text):
        assert _wait_job(page, job["id"]) == "done"

    page.locator('.nav[data-screen="library"]').click()
    page.locator("h1", has_text="Library").wait_for()
    page.reload(wait_until="networkidle")
    page.locator('.nav[data-screen="library"]').click()

    checks = [
        ("viewer cube", "#viewer-image", None),
        ("viewer clip", "#viewer-video", None),
        ("viewer beat", "#viewer-audio", None),
        (".txt", "#viewer-text", "a red cube"),
    ]
    for label, selector, expected in checks:
        card = page.locator(".card", has_text=label).first
        card.click()
        page.locator("#viewer").wait_for()
        page.locator(selector).wait_for()
        if expected:
            assert expected in page.locator("#viewer-text").inner_text()
        page.keyboard.press("Escape")
        page.locator("#viewer").wait_for(state="hidden")


def test_log_appears_quickly(page):
    page.locator('.nav[data-screen="logs"]').click()
    start = time.time()
    page.locator("#live-log").wait_for()
    assert time.time() - start < 2
