"""Playwright browser fetcher for JS-rendered public company websites (online-only; zero AI calls)."""

from __future__ import annotations

from urllib.parse import urlparse

from harvey.research.scraper import html_to_clean_text
from harvey.rules.tech_detect import detect_tech


async def fetch_public_site_playwright(url: str, timeout_ms: int = 15000) -> dict:
    """Render a JavaScript-heavy website in headless Chromium via Playwright."""
    from playwright.async_api import async_playwright

    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = f"https://{target}"
    domain = urlparse(target).netloc.lower().removeprefix("www.")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(target, wait_until="domcontentloaded", timeout=timeout_ms)
            await page.wait_for_timeout(1200)
            html = await page.content()
        finally:
            await browser.close()

    title, text = html_to_clean_text(html)
    return {
        "domain": domain,
        "website": target,
        "title": title,
        "raw_html": html[:300_000],
        "raw_text": text,
        "tech_stack": detect_tech(html),
        "source": "playwright-browser",
    }
