"""/admin/ai/... API for the Admin page's AI panel: every provider's state, the models in use and how they're doing,
the order each kind of job asks them in, and the buttons (test now, re-rank, pin a model, block a model).
Provider names are fine here: only admins can call these."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import admin
from . import ai_providers as AI
from .ai_catalog import PROVIDERS
from .responses import err

router = APIRouter(prefix="/admin/ai", tags=["admin"])


class RerankReq(BaseModel):
    provider: str | None = Field(None, max_length=40)


class PinReq(BaseModel):
    provider: str = Field(..., max_length=40)
    model: str | None = Field(None, max_length=200)


class RestoreReq(BaseModel):
    ranks: dict = Field(..., max_length=40)


class BlockReq(BaseModel):
    provider: str = Field(..., max_length=40)
    model: str = Field(..., min_length=1, max_length=200)
    blocked: bool = True


def _provider(name: str | None) -> str:
    if name not in PROVIDERS:
        err(400, "bad_provider", "That isn't one of the AI providers.")
    return name


@router.get("")
def ai_view(_=Depends(admin.admin_profile)):
    return AI.admin_view()


@router.post("/test")
def ai_test(_=Depends(admin.admin_profile)):
    """A tiny request to every provider with a key, now (spends a little free quota)."""
    from .ai_writer import _anthropic, _gemini
    return {"providers": AI.test_all(gemini=_gemini, anthropic=_anthropic), "view": AI.admin_view()}


@router.post("/rerank")
def ai_rerank(req: RerankReq, _=Depends(admin.admin_profile)):
    """Measure the models again, in the background (a minute or two); the panel shows progress."""
    names = [_provider(req.provider)] if req.provider else None
    if names and not AI.configured(names[0]):
        err(400, "no_key", f"{PROVIDERS[names[0]].label} has no key yet.")
    # what each provider's order was, so the page can offer to put it back (R13S-004)
    before = AI.snapshot_rank(names)
    return {"started": AI.rerank(names), "undo": before, **AI.admin_view()}


@router.post("/rank-restore")
def ai_rank_restore(req: RestoreReq, _=Depends(admin.admin_profile)):
    """Put the orders from before a re-rank back (and keep them if the measuring is still running)."""
    return {"restored": AI.restore_rank(req.ranks), **AI.admin_view()}


@router.post("/pin")
def ai_pin(req: PinReq, _=Depends(admin.admin_profile)):
    """Use only this model for this provider (or, with no model, go back to the measured ones)."""
    AI.pin(_provider(req.provider), (req.model or "").strip() or None)
    return AI.admin_view()


@router.post("/block")
def ai_block(req: BlockReq, profile=Depends(admin.admin_profile)):
    """Never use this model (or allow it again). A block keeps who made it and when."""
    AI.block(_provider(req.provider), req.model.strip(), req.blocked, profile.get("email"))
    return AI.admin_view()


# ---------- fill107: the Console's credit per Claude key, and the one-time "Fill the site with AI" run ----------
class CreditReq(BaseModel):
    slot: int = Field(..., ge=1, le=2)
    left_usd: float | None = Field(None, ge=0, le=100000)
    # a timestamp (seconds): when the Console's credit renews; None: not entered. rel206 (the stress test's fuzz: "renews_at": inf was kept,
    # and every read of the AI page after it failed to print): a day before 2100
    renews_at: float | None = Field(None, ge=0, le=4102444800)


class FillStartReq(BaseModel):
    cap_usd: float | None = Field(None, gt=0, le=100000)
    reads: int | None = Field(None, ge=0, le=3000)


class FillAutoReq(BaseModel):
    on: bool
    days: int | None = Field(None, ge=1, le=14)


@router.post("/credit")
def ai_credit(req: CreditReq, _=Depends(admin.admin_profile)):
    """What the Anthropic Console says is left of a key's credit and when it renews (both empty: forget them). This app's spend with the
    key from now on is taken off it; at the renewal it goes back to $100 and the next renewal is a month on; the key that renews first is
    asked first."""
    from . import ai_spend
    ai_spend.set_credit(req.slot, req.left_usd, req.renews_at)
    return AI.admin_view()


@router.get("/fill")
def ai_fill_view(_=Depends(admin.admin_profile)):
    from . import ai_fill
    return ai_fill.view()


@router.post("/fill/start")
def ai_fill_start(req: FillStartReq, profile=Depends(admin.admin_profile)):
    """Start the one-time run in the background (company reads, theme intros, weekly drafts), spending Claude's credit up to the cap."""
    from . import ai_fill
    try:
        return ai_fill.start(req.cap_usd, req.reads, by=profile.get("email") or "admin")
    except ValueError as e:
        err(409, "fill_not_started", str(e))


@router.post("/fill/stop")
def ai_fill_stop(_=Depends(admin.admin_profile)):
    from . import ai_fill
    return ai_fill.stop()


@router.post("/fill/auto")
def ai_fill_auto(req: FillAutoReq, _=Depends(admin.admin_profile)):
    """Turn the auto-run on or off: the daily job starts the run `days` before each renewal of a key's credit (before the month's end
    when no renewal is entered)."""
    from . import ai_fill
    ai_fill.set_auto(req.on, req.days)
    return ai_fill.view()
