"""BeautifulSoup4 + httpx public webpage fetcher (online-only; zero AI calls)."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from harvey.rules.tech_detect import detect_tech

USER_AGENT = "HarveyLocalResearchBot/0.3 (+local-offline-first-sales-agent)"


def html_to_clean_text(html: str, max_chars: int = 12000) -> tuple[str, str]:
    """Extract page title and clean visible text from HTML using BeautifulSoup4."""
    soup = BeautifulSoup(html or "", "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    return title, text[:max_chars]


async def fetch_public_site_bs4(url: str, timeout: float = 12.0) -> dict:
    """Fetch homepage (and /about or /contact if linked) using httpx + BeautifulSoup4."""
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = f"https://{target}"
    parsed = urlparse(target)
    domain = parsed.netloc.lower().removeprefix("www.")

    headers = {"User-Agent": USER_AGENT}
    pages_html: list[str] = []
    pages_text: list[str] = []
    title = ""

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers=headers) as client:
        resp = await client.get(target)
        resp.raise_for_status()
        home_html = resp.text
        pages_html.append(home_html)
        home_title, home_text = html_to_clean_text(home_html)
        title = home_title
        pages_text.append(home_text)
        pages = [{"url": str(resp.url), "title": home_title or "Home", "text": home_text[:6000]}]

        soup = BeautifulSoup(home_html, "html.parser")
        sub_urls = []
        sub_keywords = (
            "/about",
            "/contact",
            "/pricing",
            "/careers",
            "/services",
            "/products",
            "/product",
            "/solutions",
            "/platform",
            "/enterprise",
        )
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            low = href.lower()
            if any(k in low for k in sub_keywords):
                abs_url = urljoin(str(resp.url), href)
                if urlparse(abs_url).netloc.lower().removeprefix("www.") == domain and abs_url not in sub_urls:
                    sub_urls.append(abs_url)
        for sub in sub_urls[:4]:
            try:
                r2 = await client.get(sub)
                if r2.status_code == 200:
                    pages_html.append(r2.text)
                    sub_title, txt = html_to_clean_text(r2.text, max_chars=5000)
                    if txt:
                        pages_text.append(txt)
                        pages.append({"url": str(r2.url), "title": sub_title or sub, "text": txt})
            except httpx.HTTPError:
                continue

    combined_html = "\n".join(pages_html)[:300_000]
    combined_text = "\n\n".join(pages_text)[:14000]
    tech = detect_tech(combined_html)
    return {
        "domain": domain,
        "website": str(resp.url),
        "title": title,
        "raw_html": combined_html,
        "raw_text": combined_text,
        "pages": pages,
        "tech_stack": tech,
        "source": "bs4-scraper",
    }


async def fetch_seller_site(url: str) -> dict:
    """Fetch seller homepage + product/solution pages via BS4, with Playwright fallback for JS/WAF sites."""
    data = None
    bs4_err: Exception | None = None
    try:
        data = await fetch_public_site_bs4(url)
        if len((data.get("raw_text") or "").strip()) >= 250:
            return data
    except Exception as exc:
        bs4_err = exc

    try:
        from harvey.research.playwright_fetch import fetch_public_site_playwright

        pw_data = await fetch_public_site_playwright(url)
        if (pw_data.get("raw_text") or "").strip():
            pw_data["pages"] = [
                {
                    "url": pw_data.get("website") or url,
                    "title": pw_data.get("title") or "Homepage",
                    "text": (pw_data.get("raw_text") or "")[:8000],
                }
            ]
            return pw_data
    except Exception as pw_err:
        if data is not None:
            return data
        raise RuntimeError(f"BS4 failed ({bs4_err}); Playwright failed ({pw_err})") from pw_err

    if data is not None:
        return data
    raise bs4_err or RuntimeError(f"Failed to fetch {url}")
