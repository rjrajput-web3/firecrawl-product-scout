#!/usr/bin/env python3
"""Firecrawl Product Scout.

Turn any product / landing page into clean Markdown + a small JSON summary
(title, price hints, headings, links) using the Firecrawl scrape API.

Usage:
    export FIRECRAWL_API_KEY=fc-...
    python3 scout.py https://example.com/product --out out/

No third-party dependencies: Python 3.10+ standard library only.
Your API key is read from the environment and is never written to disk.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

API_URL = "https://api.firecrawl.dev/v2/scrape"

PRICE_RE = re.compile(
    r"(?:₹|Rs\.?|INR|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?", re.IGNORECASE
)
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$", re.MULTILINE)
LINK_RE = re.compile(r"\[([^\]]{1,80})\]\((https?://[^)\s]+)\)")


def scrape(url: str, api_key: str) -> dict:
    """Call Firecrawl /v2/scrape and return the parsed JSON payload."""
    body = json.dumps(
        {"url": url, "formats": ["markdown"], "onlyMainContent": True}
    ).encode()
    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def summarise(url: str, payload: dict) -> dict:
    """Extract a compact, useful summary from a Firecrawl payload."""
    data = payload.get("data") or {}
    markdown = data.get("markdown") or ""
    metadata = data.get("metadata") or {}

    prices = []
    for hit in PRICE_RE.findall(markdown):
        cleaned = hit.strip().rstrip(",.")
        if cleaned not in prices:
            prices.append(cleaned)

    headings = [text.strip() for _, text in HEADING_RE.findall(markdown)][:20]
    links = [
        {"text": text.strip(), "url": href}
        for text, href in LINK_RE.findall(markdown)
    ][:30]

    return {
        "url": url,
        "title": metadata.get("title") or (headings[0] if headings else ""),
        "description": metadata.get("description") or "",
        "price_hints": prices[:10],
        "headings": headings,
        "links": links,
        "word_count": len(markdown.split()),
        "_markdown": markdown,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Page to scrape, e.g. a product page")
    parser.add_argument("--out", default="out", help="Output folder (default: out)")
    args = parser.parse_args(argv)

    api_key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if not api_key:
        print(
            "Set FIRECRAWL_API_KEY first (free key: https://firecrawl.dev).",
            file=sys.stderr,
        )
        return 2

    payload = scrape(args.url, api_key)
    if not payload.get("success", True):
        print(f"Firecrawl error: {payload}", file=sys.stderr)
        return 1

    summary = summarise(args.url, payload)
    markdown = summary.pop("_markdown")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "page.md").write_text(markdown, encoding="utf-8")
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"Title : {summary['title']}")
    print(f"Prices: {', '.join(summary['price_hints']) or 'none found'}")
    print(f"Words : {summary['word_count']}")
    print(f"Saved : {out}/page.md and {out}/summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
