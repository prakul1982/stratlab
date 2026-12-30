"""ov252: a kept deck of a test's, given what today's last check leaves beside one it passed (app/engine_door, theme_routes.drawn_file)."""
import base64

from app import engine_door


def passed(meta: dict, body: bytes | None = None) -> dict:
    """The kept row's meta with today's checks said on it, and the file's own slip."""
    return {**meta, "checks": engine_door.check_key(), **({"door": engine_door.slip_of(engine_door.checked(body))} if body is not None else {})}


def kept(body: bytes) -> dict:
    """A kept file's entry as computed.get_hk gives it."""
    return {"value": base64.b64encode(body).decode(), "meta": passed({}, body)}
