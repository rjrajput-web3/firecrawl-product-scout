import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scout import summarise  # noqa: E402

SAMPLE = {
    "success": True,
    "data": {
        "markdown": (
            "# Wireless Vacuum Cleaner\n\n"
            "Now only ₹799, was ₹1,199. Prepaid ₹749.\n\n"
            "## Features\n- Cordless\n- [Buy now](https://example.com/buy)\n"
        ),
        "metadata": {
            "title": "Wireless Vacuum Cleaner",
            "description": "Portable cordless vacuum",
        },
    },
}


def test_summary_extracts_title_prices_headings_links():
    s = summarise("https://example.com/p", SAMPLE)
    assert s["title"] == "Wireless Vacuum Cleaner"
    assert "₹799" in s["price_hints"]
    assert "₹1,199" in s["price_hints"]
    assert s["headings"][0] == "Wireless Vacuum Cleaner"
    assert s["links"] == [{"text": "Buy now", "url": "https://example.com/buy"}]
    assert s["word_count"] > 5


def test_empty_payload_is_safe():
    s = summarise("https://example.com", {"data": {}})
    assert s["title"] == "" and s["price_hints"] == [] and s["word_count"] == 0

from scout import parse_price, compare, write_csv, record_history, load_history, previous_price, check_alerts
import csv as _csv

def _s(url, price):
    return {"url": url, "title": url, "lowest_price": price, "price_hints": [str(price)], "word_count": 3}

def test_parse_price():
    assert parse_price("₹1,199") == 1199.0 and parse_price("no price") is None

def test_compare_ranks_cheapest_first(tmp_path=None):
    r = compare([_s("b", 900), _s("a", 800)])
    assert r[0]["url"] == "a" and r[1]["vs_cheapest_pct"] == 12.5

def test_csv_and_history_and_alerts():
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    rows = compare([_s("a", 800), _s("b", 900)])
    write_csv(d/"c.csv", rows)
    got = list(_csv.reader((d/"c.csv").open()))
    assert got[0][0] == "url" and got[1][2] == "800"
    record_history(d/"h.jsonl", _s("a", 1000), when="2026-01-01T00:00:00+00:00")
    hist = load_history(d/"h.jsonl")
    assert previous_price(hist, "a") == 1000
    assert check_alerts(_s("a", 800), prev_price=1000, drop_pct=10)
    assert check_alerts(_s("a", 800), below=850)
    assert not check_alerts(_s("a", 950), prev_price=1000, drop_pct=10, below=900)

from scout import demo_data, build_dashboard, write_pdf
def test_demo_dashboard_and_pdf():
    rows, hist = demo_data()
    assert rows[0]["lowest_price"] == 749 and len(hist) == 20
    page = build_dashboard(rows, hist, ["ALERT demo"])
    assert "Product <em>Scout</em>" in page and "Competitor price chart" in page
    assert "Price history" in page and "<svg" in page and "ALERT demo" in page
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    write_pdf(d/"r.pdf", rows, hist, [])
    assert (d/"r.pdf").read_bytes().startswith(b"%PDF-1.4")
def test_dashboard_escapes_html():
    rows=[{"url":"https://x.example","title":"<script>x</script>","lowest_price":10,"price_hints":[],"word_count":1}]
    assert "<script>x</script>" not in build_dashboard(rows, [], [])
