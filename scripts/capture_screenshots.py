"""Capture REAL screenshots of the running Streamlit dashboard with Playwright.

Start the dashboard first:  streamlit run app/dashboard.py --server.port 8560
Then:                       python scripts/capture_screenshots.py [--video]

Writes docs/screenshots/01-overview.png .. 04-sla.png. With --video it also records the click-through
flow to scripts/_video/ (turned into demo.gif by scripts/make_gif.sh with ffmpeg).
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:8560"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
VIDEO_DIR = Path(__file__).resolve().parent / "_video"
ACCOUNT = sys.argv[sys.argv.index("--account") + 1] if "--account" in sys.argv else ""
SHOTS = [
    ("01-overview.png", "?view=overview"),
    ("02-account.png", f"?view=account&account={ACCOUNT}"),
    ("03-renewal-risk.png", "?view=renewal"),
    ("04-sla.png", "?view=sla"),
]


def wait_ready(page, retries: int = 3) -> None:
    """Wait until Streamlit has finished running the script and charts have drawn.
    Reloads if a front-end chunk failed to load (happens on a cold dev server)."""
    page.wait_for_selector("[data-testid='stMetric']", timeout=60000)
    if retries and page.locator("text=Failed to fetch dynamically imported module").count():
        page.reload()
        return wait_ready(page, retries - 1)
    page.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000)
    page.wait_for_timeout(2500)


def screenshots() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        for name, query in SHOTS:
            page.goto(BASE + "/" + query)
            wait_ready(page)
            page.screenshot(path=str(OUT / name), full_page=False)
            print("saved", OUT / name)
        browser.close()


def video() -> None:
    """Record a short click-through: overview -> account -> renewal risk -> SLA."""
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1280, "height": 800},
                                  record_video_dir=str(VIDEO_DIR), record_video_size={"width": 1280, "height": 800})
        page = ctx.new_page()
        page.goto(BASE + "/?view=overview")
        wait_ready(page)
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(1500)
        for label in ["Account drill-down", "Renewal risk", "Tickets & SLA"]:
            page.get_by_text(label, exact=True).click()
            wait_ready(page)
            page.wait_for_timeout(1500)
        ctx.close()  # finalises the .webm file
        browser.close()
    print("video saved in", VIDEO_DIR)


if __name__ == "__main__":
    video() if "--video" in sys.argv else screenshots()
