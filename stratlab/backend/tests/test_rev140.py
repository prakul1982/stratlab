"""rev140 (LIVE24 B, 6 Dec: a company page's breadcrumb links were 17 px tall on a phone): each is a 24 px tap target."""
from app import stock_pages


def test_breadcrumb_links_have_room_to_tap():
    assert "[data-crumbs] a{color:var(--muted);display:inline-block;padding:4px 0}" in stock_pages.STYLE
