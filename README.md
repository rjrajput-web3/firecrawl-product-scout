# 🔥 Firecrawl Product Scout

**Premium price intelligence for any store.** Point it at competitor or
supplier product pages and get a polished dashboard — cheapest price,
market spread, competitor chart, price-history graph, ranking table and
alerts — plus CSV, JSON and a PDF report. Zero dependencies, pure Python,
powered by the [Firecrawl](https://firecrawl.dev) scrape API.

## ✨ See it in 10 seconds (no API key)

```bash
python3 scout.py --demo --out examples --pdf examples/report.pdf
open examples/dashboard.html
```

Demo mode uses built-in sample data (4 stores, 5 days of history) so the
dashboard, charts and PDF work instantly. Ready-made samples live in
[`examples/`](examples/): `dashboard.html`, `report.pdf`, `compare.csv`,
`summary.json`.

## 🚀 Real data

```bash
export FIRECRAWL_API_KEY=fc-your-key   # free key from firecrawl.dev
python3 scout.py https://shop.example/vacuum https://rival.example/vacuum \
  --csv out/compare.csv --pdf out/report.pdf \
  --alert-below 700 --alert-drop-pct 10
```

Every run also writes:

- `out/dashboard.html` — premium dark dashboard (KPI cards, bar chart,
  SVG price-history line chart, ranking, alerts; print-friendly)
- `out/summary.json` — title, description, price hints, headings, links
- `out/history.jsonl` — one line per URL per run; schedule it with cron /
  GitHub Actions and the history graph grows by itself
- `--csv` comparison sheet and `--pdf` report when requested

## 🎯 Features

- **Competitor compare** — cheapest first, gap % vs the winner
- **Market insight** — cheapest, average, spread, history depth at a glance
- **Price history** — repeated runs build a trend line per store
- **Alerts** — target price (`--alert-below`) and drop % (`--alert-drop-pct`);
  exit code `3` when an alert fires, handy for cron/CI
- **Reports** — self-contained HTML dashboard + dependency-free PDF
- **Safe** — API key only from the environment, never written to disk;
  all page text is HTML-escaped in reports

## 🧪 Tests

```bash
python3 -m pytest tests/ -q   # 7 tests: parsing, compare, CSV, history,
                              # alerts, demo dashboard, PDF, HTML escaping
```

## Notes

- Python 3.10+, standard library only.
- Respect each site's terms and robots rules; scrape pages you are
  allowed to access, at a sensible rate.

## License

MIT
