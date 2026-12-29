# Firecrawl Product Scout

A tiny, dependency-free Python tool that turns any product or landing page
into clean Markdown plus a small JSON summary — title, price hints,
headings and links — using the [Firecrawl](https://firecrawl.dev) scrape API.

Built for quick competitor and supplier checks: point it at a product page
and get readable content you can diff, search or feed to an LLM, instead of
raw HTML full of scripts and banners.

## Quick start

```bash
export FIRECRAWL_API_KEY=fc-your-key   # free key from firecrawl.dev
python3 scout.py https://example.com/product-page --out out/
```

Output:

- `out/page.md` — the page as clean Markdown (main content only)
- `out/summary.json` — title, description, price hints, headings, links, word count

Example console output:

```text
Title : Wireless Vacuum Cleaner
Prices: ₹799, ₹1,199, ₹749
Words : 412
Saved : out/page.md and out/summary.json
```

## Why

Checking supplier and competitor pages by hand is slow, and copy-pasting
from a browser drags in navigation, popups and tracking junk. Firecrawl
returns the main content as Markdown in one API call, so this script stays
about 100 lines with zero dependencies.

## Tests

```bash
python3 -m pytest tests/ -q
```

## Notes

- Python 3.10+, standard library only.
- Your API key is read from the `FIRECRAWL_API_KEY` environment variable
  and is never stored in this repo.
- Respect each site's terms and robots rules; scrape pages you are
  allowed to access, at a sensible rate.

## License

MIT

## Price history, competitor compare, CSV, alerts

Pass several product URLs to compare competitors in one run. Every run
appends to `out/history.jsonl`, so scheduled runs build a price history.

```bash
python3 scout.py https://shop.example/vacuum https://rival.example/vacuum \
  --csv out/compare.csv --alert-below 700 --alert-drop-pct 10
```

- Comparison ranks cheapest first with `vs_cheapest_pct`.
- `--csv` writes url, title, lowest price, gap %, price hints, word count.
- `--alert-below N` fires when the lowest price hits your target;
  `--alert-drop-pct N` fires on a drop vs the last history entry.
  Exit code `3` means an alert fired (handy for cron / GitHub Actions).
