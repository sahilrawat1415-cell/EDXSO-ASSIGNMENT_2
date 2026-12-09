"""Scrapy spider for multi-page public website crawling (online-only; zero AI calls)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import scrapy
from scrapy.crawler import CrawlerProcess

from harvey.research.scraper import html_to_clean_text
from harvey.rules.tech_detect import detect_tech


class PublicProspectSpider(scrapy.Spider):
    """Lightweight Scrapy spider capturing homepage + key public subpages."""

    name = "public_prospect"
    custom_settings = {
        "LOG_ENABLED": False,
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_TIMEOUT": 12,
        "DEPTH_LIMIT": 1,
        "CLOSESPIDER_PAGECOUNT": 4,
        "USER_AGENT": "HarveyLocalResearchSpider/0.3 (+public-research)",
    }

    def __init__(self, start_url: str, output_file: str, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_urls = [start_url]
        self.output_file = output_file
        parsed = urlparse(start_url)
        host_domain = parsed.netloc.split(":")[0].lower().removeprefix("www.")
        self.allowed_domains = [host_domain]
        self.collected_html: list[str] = []
        self.collected_text: list[str] = []
        self.title = ""

    def parse(self, response):
        if response.status >= 400:
            return
        html = response.text or ""
        title, text = html_to_clean_text(html, max_chars=5000)
        if not self.title and title:
            self.title = title
        self.collected_html.append(html)
        self.collected_text.append(text)
        for href in response.css("a::attr(href)").getall():
            low = href.lower()
            if any(k in low for k in ("about", "contact", "services", "careers", "pricing")):
                yield response.follow(href, callback=self.parse_subpage)

    def parse_subpage(self, response):
        if response.status >= 400:
            return
        html = response.text or ""
        _, text = html_to_clean_text(html, max_chars=3500)
        self.collected_html.append(html)
        self.collected_text.append(text)

    def closed(self, reason):
        combined_html = "\n".join(self.collected_html)[:300_000]
        combined_text = "\n\n".join(self.collected_text)[:12000]
        payload = {
            "domain": self.allowed_domains[0].removeprefix("www."),
            "website": self.start_urls[0],
            "title": self.title,
            "raw_html": combined_html,
            "raw_text": combined_text,
            "tech_stack": detect_tech(combined_html),
            "source": "scrapy-spider",
        }
        Path(self.output_file).write_text(json.dumps(payload), encoding="utf-8")


def _run_spider_sync(url: str, out_file: str) -> None:
    process = CrawlerProcess()
    process.crawl(PublicProspectSpider, start_url=url, output_file=out_file)
    process.start()


async def crawl_public_site_scrapy(url: str) -> dict:
    """Run Scrapy crawl in an isolated subprocess so Twisted reactor stays clean inside FastAPI."""
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = f"https://{target}"

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        out_path = tmp.name

    code = (
        "from harvey.research.scrapy_spider import _run_spider_sync; "
        f"_run_spider_sync({target!r}, {out_path!r})"
    )
    proc = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
    )
    path_obj = Path(out_path)
    try:
        if proc.returncode != 0 or not path_obj.exists() or path_obj.stat().st_size == 0:
            raise RuntimeError(f"Scrapy crawl failed: {proc.stderr.strip()[:300]}")
        data = json.loads(path_obj.read_text(encoding="utf-8"))
        if not (data.get("raw_html") or "").strip() or not (data.get("raw_text") or "").strip():
            raise RuntimeError(f"Scrapy retrieved empty content for {target} (blocked by robots.txt or HTTP error).")
        return data
    finally:
        path_obj.unlink(missing_ok=True)
