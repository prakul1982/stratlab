"""ui197 round 2: the page-fill review over the golden set.

    python -m tools.page_fill [--kind company|analysis|guide|all] [slug ...]

For each page of each golden document (the company decks, the themes' analysis decks and guides, laid out as served), its drawn fill and
its tallest empty band (layout/fill.py); pages under fill.THIN or with a band over fill.BAND are marked "thin". Prints one line a page and
a count of thin pages a document."""
from __future__ import annotations

import sys

from app.theme_engine.layout import fill as FL


def company_pages(slug: str):
    from app.company_engine import serve
    from app.company_engine.model import build as MB
    from app.theme_engine import files
    from tests.company_engine import cdeck1a_fixtures as FX
    c = FX.companies()[slug]
    b = serve.build(c["region"], c["symbol"], built_at="2026-12-16T00:00:00+00:00", inputs=FX.golden(slug), readers=MB.Readers())
    return files.pages_of(serve.document_json(b.model))


def theme_pages(slug: str, kind: str, primer: bool = False):
    from app.theme_engine import files
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden(slug)
    spec = files.document(model, kind, about, F.primer_for(model) if primer else F.golden_primer(slug))
    return files.pages_of(spec)


def docs(kind: str, slugs: list[str]):
    from tests.company_engine import cdeck1a_fixtures as FX
    from tests.theme_engine import r2b_fixtures as F
    if kind in ("company", "all"):
        for s in slugs or list(FX.companies()):
            yield f"company:{s}", lambda s=s: company_pages(s)
    for k in ("analysis", "guide"):
        if kind in (k, "all"):
            for s in slugs or F.golden_slugs():
                yield f"{k}:{s}", lambda s=s, k=k: theme_pages(s, k)
                if k == "guide":
                    yield f"guide+primer:{s}", lambda s=s: theme_pages(s, "guide", primer=True)


def main(argv: list[str]) -> None:
    kind = "all"
    if "--kind" in argv:
        i = argv.index("--kind")
        kind = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    for name, get in docs(kind, argv):
        try:
            pages = get()
        except Exception as e:  # a document the fixture cannot build is said, never hidden
            print(f"{name}: not built ({type(e).__name__}: {str(e)[:80]})")
            continue
        rows = FL.review(pages)
        thin = [r for r in rows if r[2].thin()]
        print(f"{name}: {len(thin)} of {len(rows)} pages thin")
        for n, sec, f in rows:
            print(f"  p{n:<3d} {sec[:34]:34s} fill {f.fill:4.0%}  band {f.band:4.0%}{'  THIN' if f.thin() else ''}")


if __name__ == "__main__":
    main(sys.argv[1:])
