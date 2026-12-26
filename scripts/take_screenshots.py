"""Captures screenshots of the running UI into docs/screenshots/ for the README.

Usage (stack running on http://localhost:8090):
  pip install playwright && python -m playwright install chromium
  python scripts/take_screenshots.py
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:8090"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"


def sign_in(page, user_id: str) -> None:
    page.select_option("select[aria-label='demo identity']", user_id)
    page.wait_for_selector(".signin .chip:not(.warn)", timeout=10000)


def nav(page, label: str) -> None:
    page.get_by_role("button", name=label, exact=False).first.click()
    page.wait_for_timeout(700)


def shot(page, name: str) -> None:
    page.wait_for_timeout(900)
    page.screenshot(path=str(OUT / name), full_page=True)
    print("saved", name)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE)
        sign_in(page, "stu-amara")

        page.get_by_role("button", name="Ask", exact=True).click()
        page.wait_for_timeout(2500)
        shot(page, "01-ask-student-allowed.png")

        page.get_by_role("button", name="Ask", exact=True).click()
        page.wait_for_timeout(1500)
        page.fill("textarea[aria-label='question']", "Explain the CS101 exam moderation adjustment for question four")
        page.select_option("select[aria-label='classification']", "faculty")
        page.get_by_role("button", name="Ask", exact=True).click()
        page.wait_for_timeout(2500)
        shot(page, "02-ask-student-denied.png")

        sign_in(page, "aud-patel")
        nav(page, "Policy control plane")
        shot(page, "03-control-plane-bundles.png")

        nav(page, "Audit trail")
        shot(page, "04-audit-trail.png")

        sign_in(page, "op-chen")
        nav(page, "Ingestion pipeline")
        page.get_by_role("button", name="Run ingestion").click()
        page.wait_for_timeout(2500)
        shot(page, "05-ingestion.png")

        nav(page, "API reference")
        shot(page, "06-api-reference.png")

        nav(page, "About this Project")
        shot(page, "07-kb-about.png")

        nav(page, "Term Glossary")
        shot(page, "08-kb-glossary.png")

        nav(page, "Tools & Frameworks")
        shot(page, "09-kb-tools.png")

        nav(page, "Explain the Code")
        shot(page, "10-kb-code.png")

        nav(page, "Check My Understanding")
        shot(page, "11-check-understanding.png")
        browser.close()


if __name__ == "__main__":
    main()
