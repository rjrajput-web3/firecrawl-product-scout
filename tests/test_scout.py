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
