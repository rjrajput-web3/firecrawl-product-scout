#!/usr/bin/env python3
"""Firecrawl Product Scout — premium price-intelligence dashboard.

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
import argparse, csv, html, json, os, re, sys, urllib.request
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

# --- premium dashboard / reports ----------------------------------------
def demo_data():
    """Built-in sample so anyone can see the dashboard with no API key."""
    base=[("Zenvora Store","https://buyzenvora.myshopify.com/products/wireless-portable-vacuum-cleaner",799,1199),
          ("Supplier A","https://supplier-a.example/vacuum",749,999),
          ("Marketplace B","https://marketplace-b.example/vacuum",899,1299),
          ("Rival Store C","https://rival-c.example/vacuum",849,1099)]
    summaries=[]
    for title,url,price,was in base:
        summaries.append({"url":url,"title":title,"description":"Demo product page",
          "price_hints":[f"₹{price:,}",f"₹{was:,}"],"lowest_price":float(price),
          "headings":[title,"Features"],"links":[],"word_count":420})
    history=[]
    series={"Zenvora Store":[899,879,849,829,799],"Supplier A":[799,779,769,759,749],
            "Marketplace B":[999,949,929,899,899],"Rival Store C":[899,879,869,859,849]}
    for i,day in enumerate(["2026-12-25","2026-12-26","2026-12-27","2026-12-28","2026-12-29"]):
        for title,url,price,was in base:
            history.append({"ts":day+"T09:00:00+00:00","url":url,"title":title,
                            "lowest_price":float(series[title][i]),"price_hints":[]})
    return compare(summaries),history

def _money(v):
    return "—" if v is None else f"₹{v:,.0f}"

def _bar_chart(rows):
    vals=[r["lowest_price"] for r in rows if r.get("lowest_price")]
    if not vals: return "<p class=muted>No prices found.</p>"
    mx=max(vals); out=[]
    for r in rows:
        v=r.get("lowest_price"); w=0 if not v else max(4,v/mx*100)
        out.append(f"<div class=bar-row><span>{html.escape(r['title'] or r['url'])}</span>"
                   f"<div class=track><i style='width:{w:.1f}%'></i></div><b>{_money(v)}</b></div>")
    return "".join(out)

def _line_chart(history):
    by={}
    for h in history:
        if h.get("lowest_price"): by.setdefault(h["title"] or h["url"],[]).append(h)
    if not by: return "<p class=muted>Run again over time to build history.</p>"
    vals=[h["lowest_price"] for v in by.values() for h in v]
    lo,hi=min(vals),max(vals); span=(hi-lo) or 1
    colors=["#34d399","#fbbf24","#60a5fa","#f472b6","#a78bfa"]
    paths=[]; legend=[]
    for idx,(name,rows) in enumerate(by.items()):
        rows=sorted(rows,key=lambda x:x["ts"]); pts=[]
        for i,r in enumerate(rows):
            x=40+(620*i/max(1,len(rows)-1)); y=230-((r["lowest_price"]-lo)/span*190)
            pts.append(f"{x:.1f},{y:.1f}")
        c=colors[idx%len(colors)]
        paths.append(f"<polyline points='{' '.join(pts)}' fill=none stroke='{c}' stroke-width=3 stroke-linecap=round/>")
        legend.append(f"<span><i style='background:{c}'></i>{html.escape(name)}</span>")
    return (f"<svg viewBox='0 0 700 260' role=img aria-label='Price history chart'>"
            f"<line x1=40 y1=230 x2=660 y2=230 stroke='#334155'/>{''.join(paths)}</svg>"
            f"<div class=legend>{''.join(legend)}</div>")

def build_dashboard(summaries,history=None,alerts=None,generated=None):
    history=history or []; alerts=alerts or []
    rows=compare([dict(s) for s in summaries])
    prices=[r["lowest_price"] for r in rows if r.get("lowest_price")]
    cheapest=rows[0] if rows and prices else None
    avg=sum(prices)/len(prices) if prices else None
    spread=(max(prices)-min(prices)) if len(prices)>1 else 0
    cards=[("Cheapest now",_money(min(prices) if prices else None),cheapest["title"] if cheapest else "No data"),
           ("Average price",_money(avg),f"{len(prices)} priced pages"),
           ("Price spread",_money(spread),"highest − lowest"),
           ("History points",str(len(history)),"recorded checks")]
    card_html="".join(f"<section class=card><small>{a}</small><strong>{b}</strong><span>{html.escape(str(c))}</span></section>" for a,b,c in cards)
    table="".join(f"<tr><td>{i+1}</td><td><a href='{html.escape(r['url'],quote=True)}'>{html.escape(r['title'] or r['url'])}</a></td>"
                  f"<td>{_money(r.get('lowest_price'))}</td><td>{'' if r.get('vs_cheapest_pct') is None else str(r['vs_cheapest_pct'])+'%'}</td>"
                  f"<td>{html.escape(', '.join(r.get('price_hints',[])))}</td></tr>" for i,r in enumerate(rows))
    alert_html="".join(f"<li>{html.escape(a)}</li>" for a in alerts) or "<li>No alerts fired in this run.</li>"
    when=generated or datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    insight=(f"{cheapest['title']} is cheapest at {_money(cheapest['lowest_price'])}; "
             f"the market spread is {_money(spread)}." if cheapest else "No priced pages yet.")
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content='width=device-width,initial-scale=1'><title>Firecrawl Product Scout</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:Inter,system-ui,sans-serif;background:#07111f;color:#e5eefc}}
.wrap{{max-width:1180px;margin:auto;padding:36px 20px 56px}}header{{display:flex;justify-content:space-between;gap:20px;align-items:end}}
h1{{font-size:clamp(32px,5vw,58px);margin:0;letter-spacing:-.04em}}h1 em{{color:#34d399;font-style:normal}}
.sub,.muted{{color:#94a3b8}}.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:28px 0}}
.card,.panel{{background:linear-gradient(145deg,#0f1e33,#0a1626);border:1px solid #1e3a5f;border-radius:20px;padding:22px;box-shadow:0 18px 50px #0006}}
.card small{{color:#94a3b8;text-transform:uppercase;letter-spacing:.12em}}.card strong{{display:block;font-size:34px;margin:8px 0}}
.card span{{color:#a7f3d0}}.panel{{margin:16px 0}}.bar-row{{display:grid;grid-template-columns:180px 1fr 90px;gap:14px;align-items:center;margin:14px 0}}
.track{{height:16px;background:#16283f;border-radius:99px;overflow:hidden}}.track i{{display:block;height:100%;background:linear-gradient(90deg,#059669,#34d399,#fbbf24);border-radius:99px}}
table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:13px;border-bottom:1px solid #1e3a5f}}a{{color:#7dd3fc}}
.legend{{display:flex;gap:18px;flex-wrap:wrap;color:#cbd5e1}}.legend i{{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:7px}}
.insight{{font-size:20px;line-height:1.5}}@media(max-width:800px){{.grid{{grid-template-columns:1fr 1fr}}.bar-row{{grid-template-columns:110px 1fr 70px}}header{{display:block}}}}
@media print{{body{{background:#fff;color:#111}}.card,.panel{{box-shadow:none}}}}
</style></head><body><main class=wrap>
<header><div><p class=sub>FIRECRAWL PRICE INTELLIGENCE</p><h1>Product <em>Scout</em></h1>
<p class=sub>Competitor prices, history and alerts — one clean report.</p></div><p class=sub>{when}</p></header>
<div class=grid>{card_html}</div>
<section class=panel><h2>Market insight</h2><p class=insight>{html.escape(insight)}</p></section>
<section class=panel><h2>Competitor price chart</h2>{_bar_chart(rows)}</section>
<section class=panel><h2>Price history</h2>{_line_chart(history)}</section>
<section class=panel><h2>Ranking</h2><div style='overflow:auto'><table><thead><tr><th>#</th><th>Page</th><th>Lowest</th><th>Vs cheapest</th><th>Price hints</th></tr></thead><tbody>{table}</tbody></table></div></section>
<section class=panel><h2>Alerts</h2><ul>{alert_html}</ul></section>
<footer class=sub>Generated by Firecrawl Product Scout · Demo prices are sample data when --demo is used.</footer>
</main></body></html>"""

def write_dashboard(path,summaries,history=None,alerts=None):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(build_dashboard(summaries,history,alerts),encoding="utf-8"); return p

def write_pdf(path,summaries,history=None,alerts=None):
    """Small dependency-free PDF report (text summary)."""
    rows=compare([dict(s) for s in summaries]); alerts=alerts or []
    lines=["Firecrawl Product Scout","Price intelligence report",""]
    for i,r in enumerate(rows,1):
        lines.append(f"{i}. {r['title'] or r['url']}  {_money(r.get('lowest_price'))}  vs cheapest {r.get('vs_cheapest_pct')}%")
        lines.append(f"   {r['url']}")
    lines += ["",f"History points: {len(history or [])}","Alerts:"]+(alerts or ["No alerts fired."])
    def esc(t): return t.replace("\\","\\\\").replace("(","\\(").replace(")","\\)").encode("latin-1","replace").decode("latin-1")
    stream=["BT /F1 20 Tf 48 790 Td (Firecrawl Product Scout) Tj ET"]
    y=755
    for line in lines[1:42]:
        stream.append(f"BT /F1 11 Tf 48 {y} Td ({esc(line[:105])}) Tj ET"); y-=18
    data="\n".join(stream).encode("latin-1","replace")
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
          b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
          b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
          b"<< /Length "+str(len(data)).encode()+b" >>\nstream\n"+data+b"\nendstream"]
    pdf=bytearray(b"%PDF-1.4\n"); offsets=[]
    for i,obj in enumerate(objs,1):
        offsets.append(len(pdf)); pdf+=f"{i} 0 obj\n".encode()+obj+b"\nendobj\n"
    xref=len(pdf); pdf+=f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
    for o in offsets: pdf+=f"{o:010d} 00000 n \n".encode()
    pdf+=f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(pdf); return p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("urls", nargs="*", help="One or more product pages (competitors)")
    ap.add_argument("--demo", action="store_true", help="Use built-in demo data, no API key needed")
    ap.add_argument("--report", help="HTML dashboard path (default: <out>/dashboard.html)")
    ap.add_argument("--pdf", help="Also write a PDF report to this path")
    ap.add_argument("--out", default="out")
    ap.add_argument("--csv", help="Also write a comparison CSV to this path")
    ap.add_argument("--history", default=None, help="History JSONL (default: <out>/history.jsonl)")
    ap.add_argument("--alert-below", type=float, help="Alert if lowest price <= this")
    ap.add_argument("--alert-drop-pct", type=float, help="Alert if price fell this %% vs history")
    args = ap.parse_args(argv)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    history = args.history or str(out / "history.jsonl")
    old = load_history(history)
    summaries = []
    if args.demo:
        summaries, demo_history = demo_data()
        if not old: old = demo_history
    elif not args.urls:
        ap.error("give product URLs or use --demo")
    key = os.environ.get("FIRECRAWL_API_KEY", "")
    if not args.demo and not key:
        print("Set FIRECRAWL_API_KEY first (free key: https://firecrawl.dev).", file=sys.stderr); return 2
    for url in ([] if args.demo else args.urls):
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
        if not args.demo: record_history(history, s)
        print(f"{s['title'] or s['url']}  lowest={s.get('lowest_price')}  "
              f"vs_cheapest={s.get('vs_cheapest_pct')}%  {s['url']}")
    for a in alerts: print(a)
    report = args.report or str(out / "dashboard.html")
    all_history = old if args.demo else load_history(history)
    write_dashboard(report, ranked, all_history, alerts)
    if args.pdf: write_pdf(args.pdf, ranked, all_history, alerts)
    print(f"Saved: {out}/summary.json, dashboard {report}" + (f", pdf {args.pdf}" if args.pdf else "") + (f", csv {args.csv}" if args.csv else ""))
    return 3 if alerts else 0  # exit 3 = alert fired, handy for cron/CI

if __name__ == "__main__":
    raise SystemExit(main())
