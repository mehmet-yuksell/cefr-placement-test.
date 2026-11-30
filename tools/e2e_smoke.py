"""End-to-end smoke test of the running stack in a real browser (Playwright, Chromium).

    python tools/e2e_smoke.py --base-url http://localhost:3000 --screenshots docs/screenshots/web

It walks the whole test-taker journey through the web frontend and the API:
landing page and language switch, start, the part-end confirmation (and the
"review" escape), the locked navigator boxes, going back and changing an
answer, reloading mid-test, finishing, the result page and the PDF download,
and a 375 px wide phone layout without horizontal scrolling.
Exit status 0 means every check passed.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

TEST_LENGTH = 28
STAGE_ENDS = (10, 20, 28)


def option(page: Page, index: int):
    return page.get_by_role("radio").nth(index)


def counter(page: Page) -> str:
    return page.locator("form p[aria-live]").first.inner_text()


def answer(page: Page, index: int = 0) -> None:
    """Answer the question on screen; confirm the dialog when it ends a part."""
    before = counter(page)
    number = int(before.split()[0])
    # Read the navigator first: an open dialog hides the rest of the page from the accessibility tree.
    ends_part = number in STAGE_ENDS and number == _frontier(page)
    option(page, index).click()
    page.get_by_role("button", name=re.compile("İleri|Next")).click()
    if ends_part:
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        dialog.get_by_role("button").last.click()
    if "/result/" in page.url:
        return
    page.wait_for_function(
        "([before]) => !location.pathname.startsWith('/test') ||"
        " document.querySelector('form p[aria-live]')?.innerText !== before",
        arg=[before],
        timeout=10_000,
    )


def _frontier(page: Page) -> int:
    """1-based number of the first unanswered question (the dashed 'next' box, or the current one)."""
    boxes = page.get_by_role("navigation").locator("button[data-state]")
    states = boxes.evaluate_all("els => els.map(e => e.dataset.state)")
    answered = sum(1 for s in states if s in ("answered", "locked"))
    return answered + 1


def run(base_url: str, shots: Path | None, headed: bool) -> None:
    def shot(page: Page, name: str) -> None:
        if shots is not None:
            shots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shots / f"{name}.png"), full_page=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not headed)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        page.goto(base_url)
        expect(page.get_by_role("heading", level=1)).to_contain_text("15")
        page.get_by_role("button", name="EN", exact=True).click()
        expect(page.get_by_role("button", name=re.compile("Start the test"))).to_be_visible()
        page.get_by_role("button", name="TR", exact=True).click()
        # No email field any more, and Google is not contacted unless the user asks for it.
        expect(page.locator("input[type=email]")).to_have_count(0)
        assert not page.evaluate(
            "performance.getEntriesByType('resource').some(e => !e.name.startsWith(location.origin))"
        ), "the landing page contacted another origin"
        shot(page, "01-landing")

        page.get_by_role("link", name="Gizlilik").click()
        page.wait_for_url("**/gizlilik")
        expect(page.get_by_role("heading", level=1)).to_contain_text("Aydınlatma")
        page.get_by_role("link", name="English version").click()
        page.wait_for_url("**/privacy")
        expect(page.get_by_role("heading", level=1)).to_have_text("Privacy Notice")
        shot(page, "11-privacy")
        page.goto(base_url)

        page.get_by_role("button", name=re.compile("Teste başla")).click()
        page.wait_for_url("**/test")
        expect(page.get_by_role("radio").first).to_be_visible()
        shot(page, "02-question")

        # Keyboard: choose with a digit, change with a letter, go on with Enter.
        page.keyboard.press("2")
        expect(option(page, 1)).to_be_checked()
        page.keyboard.press("a")
        expect(option(page, 0)).to_be_checked()
        page.keyboard.press("Enter")
        expect(page.locator("form p[aria-live]").first).to_contain_text("2")

        for _ in range(STAGE_ENDS[0] - 2):
            answer(page)
        # Question 10 ends part 1: the dialog appears, and "review" keeps the part open.
        option(page, 1).click()
        page.get_by_role("button", name=re.compile("İleri")).click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        shot(page, "03-part-end-confirmation")
        dialog.get_by_role("button", name=re.compile("Gözden")).click()
        expect(dialog).to_be_hidden()
        nav = page.get_by_role("navigation")
        expect(nav.get_by_role("button", name=re.compile(r"^Soru 1:"))).to_be_enabled()
        page.get_by_role("button", name=re.compile("İleri")).click()
        dialog.get_by_role("button").last.click()
        expect(nav.get_by_role("button", name=re.compile(r"^Soru 1:"))).to_be_disabled()
        expect(nav.get_by_role("button", name=re.compile(r"^Soru 11:"))).to_have_attribute("aria-current", "step")

        # Within part 2: answer two, go back one and change it.
        answer(page, 0)
        answer(page, 0)
        page.get_by_role("button", name=re.compile("Geri")).click()
        expect(page.locator("form p[aria-live]").first).to_contain_text("12")
        expect(option(page, 0)).to_be_checked()
        option(page, 2).click()
        page.get_by_role("button", name=re.compile("İleri")).click()
        expect(page.locator("form p[aria-live]").first).to_contain_text("13")
        nav.get_by_role("button", name=re.compile(r"^Soru 12:")).click()
        expect(option(page, 2)).to_be_checked()
        shot(page, "04-back-and-change")

        # A reload keeps the test (the answers live on the server).
        page.reload()
        expect(page.locator("form p[aria-live]").first).to_contain_text("13")
        expect(nav.get_by_role("button", name=re.compile(r"^Soru 12:"))).to_be_enabled()

        while "/result/" not in page.url:
            answer(page, 1)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        expect(page.get_by_text(re.compile(r"\d+/100")).first).to_be_visible()
        shot(page, "05-result")
        with page.expect_download() as download:
            page.get_by_role("button", name=re.compile("PDF")).click()
        assert download.value.suggested_filename == "result-card-tr.pdf", download.value.suggested_filename
        page.get_by_role("button", name="EN", exact=True).click()
        expect(page.get_by_role("button", name="Download result card as PDF")).to_be_visible()
        page.get_by_role("button", name="TR", exact=True).click()

        # Share: consent, link, public verification page with its OpenGraph image, then revoke -> 404.
        page.get_by_role("button", name=re.compile("Sonucu paylaş")).click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_role("button", name="Bağlantı oluştur")).to_be_disabled()
        dialog.get_by_role("checkbox").check()
        dialog.get_by_role("button", name="Bağlantı oluştur").click()
        link = page.get_by_role("textbox", name="Paylaşım bağlantısı")
        expect(link).to_have_value(re.compile(r"/verify/[A-Za-z0-9_-]{38}$"))
        verify_url = link.input_value()
        shot(page, "08-result-shared")
        public = context.new_page()
        public.goto(verify_url)
        expect(public.get_by_role("note")).to_contain_text("resmî sertifika değildir")
        expect(public.get_by_text("Tahmini CEFR seviyesi")).to_be_visible()
        og = public.locator('meta[property="og:image"]').get_attribute("content")
        assert og and "opengraph-image" in og, og
        image = public.request.get(og)
        assert image.status == 200 and image.headers["content-type"] == "image/png", image.status
        shot(public, "09-verify")
        page.get_by_role("button", name=re.compile("Paylaşımı geri al")).click()
        expect(page.get_by_role("button", name=re.compile("Sonucu paylaş"))).to_be_visible()
        gone = public.goto(verify_url)
        assert gone is not None and gone.status == 404, gone.status if gone else None
        public.close()

        phone = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True)
        mobile = phone.new_page()
        mobile.goto(base_url)
        overflow = mobile.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"horizontal overflow of {overflow}px at 375px"
        shot(mobile, "06-landing-phone")
        mobile.get_by_role("button", name=re.compile("Teste başla")).click()
        mobile.wait_for_url("**/test")
        expect(mobile.get_by_role("navigation").locator("button[data-state]")).to_have_count(TEST_LENGTH)
        overflow = mobile.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"horizontal overflow of {overflow}px on the test screen at 375px"
        shot(mobile, "07-question-phone")

        assert not errors, f"page errors: {errors}"
        browser.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://localhost:3000")
    parser.add_argument("--screenshots", type=Path, default=None)
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args(argv)
    run(args.base_url.rstrip("/"), args.screenshots, args.headed)
    print("e2e smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
