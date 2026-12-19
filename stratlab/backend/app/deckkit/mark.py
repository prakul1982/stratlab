"""The StratLab mark and the "Made with" line (rm199: moved unchanged from deck.py): the mark's shapes (`MARK_BOX`, `_mark_polys`, drawn on
the social cards), `MADE_WITH` and a theme's public address (`theme_address`), which a Free plan's theme deck prints on every page."""
from __future__ import annotations

import re


# the mark (lib/brand.ts MARK and MARK_COLORS; unit/export.test.mjs keeps the two in step): the gradients' middle stops as flat fills
MARK_BOX = (254, 174, 156, 382)


MARK_PATHS = {
    "ribbon": "M266,308C268,322 300,338 330,352C370,372 400,392 404,418C408,432 394,448 390,460C390,440 360,416 320,396C285,378 262,362 257,343C254,330 258,316 266,308Z",
    "green": "M345,252C310,268 266,290 266,308C268,322 300,338 330,352C370,372 400,392 404,418V234Q404,230 400,230H361Q357,230 357,234V348L345,342Z",
    "red": "M257,343C262,362 285,378 320,396C362,416 391,436 390,460C390,480 350,510 316,530V405L306,399V453Q306,457 302,457H261Q257,457 257,453Z",
}


MARK_WICKS = {"greenWick": (381, 177, 10, 56), "redWick": (277, 455, 11, 98)}


MARK_FILL = {"ribbon": "FFFFFF", "greenWick": "12C48A", "green": "0C8A5C", "redWick": "FF444B", "red": "E6333C"}


def _mark_polys() -> list[tuple[str, list[tuple[float, float]]]]:
    """The mark's shapes as polygons in its own units: curves flattened to short lines, which either file can fill."""
    out = []

    def path(d):
        toks = re.findall(r"[MCVHQLZ]|-?\d+(?:\.\d+)?", d)
        pts, i, cur, cmd = [], 0, (0.0, 0.0), None
        while i < len(toks):
            if toks[i].isalpha():
                cmd = toks[i]
                i += 1
                if cmd == "Z":
                    continue
            num = lambda k: float(toks[i + k])  # noqa: E731
            if cmd in ("M", "L"):
                cur = (num(0), num(1))
                pts.append(cur)
                i += 2
            elif cmd == "H":
                cur = (num(0), cur[1])
                pts.append(cur)
                i += 1
            elif cmd == "V":
                cur = (cur[0], num(0))
                pts.append(cur)
                i += 1
            elif cmd == "C":
                p0, p1, p2, p3 = cur, (num(0), num(1)), (num(2), num(3)), (num(4), num(5))
                for k in range(1, 13):
                    t = k / 12
                    pts.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * bq + 3 * (1 - t) * t * t * cq + t ** 3 * dq
                                     for a, bq, cq, dq in zip(p0, p1, p2, p3)))
                cur = p3
                i += 6
            elif cmd == "Q":
                p0, p1, p2 = cur, (num(0), num(1)), (num(2), num(3))
                for k in range(1, 5):
                    t = k / 4
                    pts.append(tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * bq + t * t * cq for a, bq, cq in zip(p0, p1, p2)))
                cur = p2
                i += 4
            else:
                i += 1
        return pts

    for key in ("ribbon", "greenWick", "green", "redWick", "red"):
        if key in MARK_WICKS:
            x, y, w, h = MARK_WICKS[key]
            out.append((MARK_FILL[key], [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]))
        else:
            out.append((MARK_FILL[key], path(MARK_PATHS[key])))
    return out


# price102 (owner, 28 Nov, GTM P2): every page of a Free plan's theme deck carries this, with the theme's public page after it
MADE_WITH = "Made with StratLab · stratlab.studio"


def theme_address(region: str | None, sector: str) -> str:
    """The theme's public page as the footer writes it ("stratlab.studio/themes/in/defence"), else the market's themes, else the site."""
    try:
        from .. import public_themes
        return public_themes.public_address(region, sector)
    except Exception:
        return "stratlab.studio"
