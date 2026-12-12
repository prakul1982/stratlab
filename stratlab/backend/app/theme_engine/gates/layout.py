"""H: the layout gates L1-L9 (plan 5) folded into the gate report. The checks themselves are builder A's (layout/checks.py: `check` over a
document's laid-out pages, `check_scene` over one visual); this module calls them and says plainly when they could not run.

- `pages`: the page scenes of a document (paginate.compose), with its `pagination` and the `required` sections (L4, L6, L8 and the
  paginator's problems are page-level);
- `scenes`: the web page's visuals as scene JSON, {block id: {"wide": scene, "narrow": scene}} (serve's v2 page): each width class is
  checked on its own (L1, L2, L3, L5, L7, L9), with the class in the subject.

layout/ is imported when a check runs, so this module loads in a checkout without it; then no L check runs and `incomplete_notes` says so
(the grade is "incomplete", never A-C)."""
from __future__ import annotations

from typing import Any

from ..contracts import Finding


def available() -> bool:
    try:
        from ..layout import checks  # noqa: F401
        from ..layout import scene  # noqa: F401
    except ImportError:
        return False
    return True


def incomplete_notes() -> list[str]:
    return [] if available() else ["layout: layout/checks.py is not in this build, so L1-L9 were not run"]


def _scene(x: Any):
    from ..layout.scene import Scene
    return x if isinstance(x, Scene) else Scene.from_dict(x)


def check(pages: list | None = None, pagination=None, required: list[str] | tuple = (), scenes: dict[str, Any] | None = None) -> list[Finding]:
    if not available():
        return []
    from ..layout import checks
    out: list[Finding] = []
    if pages is not None:
        out += checks.check([_scene(p) for p in pages], pagination, required)
    for bid, by_class in sorted((scenes or {}).items()):
        classes = by_class.items() if isinstance(by_class, dict) and not {"w", "h", "items"} <= set(by_class) else [("", by_class)]
        for cls, sc in classes:
            subject = f"web:{bid}" + (f":{cls}" if cls else "")
            out += checks.check_scene(_scene(sc), subject)
    uniq, keys = [], set()
    for f in out:
        k = (f.code, f.subject, f.message)
        if k not in keys:
            keys.add(k)
            uniq.append(f)
    return uniq
