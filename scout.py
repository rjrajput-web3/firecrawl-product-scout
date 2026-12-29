#!/usr/bin/env python3
"""Firecrawl Product Scout — price history, competitor compare, CSV, alerts.

Usage:
  export FIRECRAWL_API_KEY=fc-...
  python3 scout.py https://shop.example/p1 https://rival.example/p1 \
      --out out/ --csv out/compare.csv --alert-below 700 --alert-drop-pct 10

Every run appends one JSON line per URL to the history file, so repeated
runs (cron, Task Scheduler, GitHub Actions) build a price history you can
diff. No third-party dependencies; the API key comes from the environment
and is never written to disk.
"""
from __future__ import annotations
import argparse, csv, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://api.firecrawl.dev/v2/scrape"
PRICE_RE = re.compile(r"(?:₹|Rs\.?|INR|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?", re.IGNORECASE)
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$", re.MULTILINE)
LINK_RE = re.compile(r"\[([^\]]{1,80})\]\((https?://[^)\s]+)\)")

def scrape(url, api_key):
    body = json.dumps({"url": url, "formats": ["markdown"], "onlyMainContent": True}).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())

def parse_price(text):
    """'₹1,199' -> 1199.0 ; no digits -> None"""
    m = re.search(r"\d[\d,]*(?:\.\d{1,2})?", text or "")
    return float(m.group().replace(",", "")) if m else None

def summarise(url, payload):
    data = payload.get("data") or {}
    md = data.get("markdown") or ""
    meta = data.get("metadata") or {}
    prices = []
    for hit in PRICE_RE.findall(md):
        c = hit.strip().rstrip(",.")
        if c not in prices: prices.append(c)
    headings = [t.strip() for _, t in HEADING_RE.findall(md)][:20]
    links = [{"text": t.strip(), "url": h} for t, h in LINK_RE.findall(md)][:30]
    numeric = [p for p in (parse_price(x) for x in prices) if p]
    return {"url": url, "title": meta.get("title") or (headings[0] if headings else ""),
            "description": meta.get("description") or "", "price_hints": prices[:10],
            "lowest_price": min(numeric) if numeric else None,
            "headings": headings, "links": links,
            "word_count": len(md.split()), "_markdown": md}

# --- price history -------------------------------------------------------
def record_history(path, summary, when=None):
    row = {"ts": when or datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "url": summary["url"], "title": summary["title"],
           "lowest_price": summary.get("lowest_price"),
           "price_hints": summary.get("price_hints", [])}
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row

def load_history(path):
    p = Path(path)
    if not p.exists(): return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try: rows.append(json.loads(line))
        except json.JSONDecodeError: pass
    return rows

def previous_price(rows, url):
    """Last recorded lowest_price for url, ignoring the newest row if asked by caller."""
    for r in reversed(rows):
        if r.get("url") == url and r.get("lowest_price"):
            return r["lowest_price"]
    return None

# --- competitor compare + CSV -------------------------------------------
def compare(summaries):
    ranked = sorted(summaries, key=lambda s: (s.get("lowest_price") is None, s.get("lowest_price") or 0))
    best = ranked[0]["lowest_price"] if ranked and ranked[0].get("lowest_price") else None
    for s in ranked:
        s["vs_cheapest_pct"] = (round((s["lowest_price"] - best) / best * 100, 1)
                                if best and s.get("lowest_price") else None)
    return ranked

def write_csv(path, summaries):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["url", "title", "lowest_price", "vs_cheapest_pct", "price_hints", "word_count"])
        for s in summaries:
            w.writerow([s["url"], s["title"], s.get("lowest_price") or "",
                        s.get("vs_cheapest_pct") if s.get("vs_cheapest_pct") is not None else "",
                        " | ".join(s.get("price_hints", [])), s.get("word_count", "")])
    return p

# --- alerts --------------------------------------------------------------
def check_alerts(summary, prev_price=None, below=None, drop_pct=None):
    alerts, price = [], summary.get("lowest_price")
    if price is None: return alerts
    if below is not None and price <= below:
        alerts.append(f"ALERT {summary['url']}: price {price:g} <= target {below:g}")
    if prev_price and drop_pct is not None and price < prev_price:
        drop = (prev_price - price) / prev_price * 100
        if drop >= drop_pct:
            alerts.append(f"ALERT {summary['url']}: dropped {drop:.1f}% ({prev_price:g} -> {price:g})")
    return alerts

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("urls", nargs="+", help="One or more product pages (competitors)")
    ap.add_argument("--out", default="out")
    ap.add_argument("--csv", help="Also write a comparison CSV to this path")
    ap.add_argument("--history", default=None, help="History JSONL (default: <out>/history.jsonl)")
    ap.add_argument("--alert-below", type=float, help="Alert if lowest price <= this")
    ap.add_argument("--alert-drop-pct", type=float, help="Alert if price fell this %% vs history")
    args = ap.parse_args(argv)
    key = os.environ.get("FIRECRAWL_API_KEY", "")
    if not key:
        print("Set FIRECRAWL_API_KEY first (free key: https://firecrawl.dev).", file=sys.stderr); return 2
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    history = args.history or str(out / "history.jsonl")
    old = load_history(history)
    summaries = []
    for url in args.urls:
        payload = scrape(url, key)
        if not payload.get("success", True):
            print(f"Firecrawl error for {url}: {payload}", file=sys.stderr); return 1
        s = summarise(url, payload); md = s.pop("_markdown")
        slug = re.sub(r"[^a-z0-9]+", "-", url.lower()).strip("-")[-60:]
        (out / f"{slug}.md").write_text(md, encoding="utf-8")
        summaries.append(s)
    ranked = compare(summaries)
    (out / "summary.json").write_text(json.dumps(ranked, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.csv: write_csv(args.csv, ranked)
    alerts = []
    for s in ranked:
        alerts += check_alerts(s, previous_price(old, s["url"]), args.alert_below, args.alert_drop_pct)
        record_history(history, s)
        print(f"{s['title'] or s['url']}  lowest={s.get('lowest_price')}  "
              f"vs_cheapest={s.get('vs_cheapest_pct')}%  {s['url']}")
    for a in alerts: print(a)
    print(f"Saved: {out}/summary.json, history {history}" + (f", csv {args.csv}" if args.csv else ""))
    return 3 if alerts else 0  # exit 3 = alert fired, handy for cron/CI

if __name__ == "__main__":
    raise SystemExit(main())
