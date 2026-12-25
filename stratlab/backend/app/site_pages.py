"""The site's own public pages (the landing page and the policies), for the sitemap: each address and the day its words
last changed. The same list is in the web app's frontend/src/content/seo.ts (the pages marked index: true whose canonical address is their own: /pricing names /plans and is left out);
frontend/unit/seo.test.mjs fails when the two differ, so a page can't be added to one and forgotten in the other.
Change a date when the page's words change."""
from . import library, library_seed

# (address, day the page's words last changed)
PAGES = [
    ("/", "2026-11-04"),
    ("/plans", "2026-10-24"),
    ("/faq", "2026-10-08"),
    ("/library", "2026-10-24"),
    ("/terms", "2026-12-25"),          # rel226: the tax pass runs to 31 October; rel225: email sign-in named; follow211: one company's deck
    ("/privacy", "2026-12-24"),          # rel225: email sign-in named; follow211: companies followed by email
    ("/refunds", "2026-12-25"),
    ("/contact", "2026-09-26"),
    ("/about", "2026-11-13"),
    ("/tax/advance-tax", "2026-12-03"),          # tax122: the advance-tax try-out landing (frontend/src/content/taxLanding.ts; /tax names it as canonical)
]

# pages of our own that the server draws (not the web app, so they aren't in seo.ts): address → the day its words last changed
DRAWN = {"/streak-alternative": "2026-12-25"}          # Release 235: streak_page.py


def library_pages() -> list[tuple[str, str | None]]:
    """StratLab's own library strategies that visitors can open (/library/<id>), with the day each was published. Only the seeded ones: the build writes a page
    for those alone (there's no /library rewrite to the app), so any other id would be a 404."""
    built = {library_seed.entry_id(slug, pid) for slug, s in library_seed.STRATEGIES.items() for _, pid in s["groups"]}
    out = []
    for e in library.public_entries():
        if e.get("id") in built and library.ID.match(e["id"]):
            out.append((f"/library/{e['id']}", str(e.get("published_at") or "")[:10] or None))
    return sorted(out)
