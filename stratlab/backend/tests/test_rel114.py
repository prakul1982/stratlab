"""rel114 (owner, 5 Dec): the growth switches and "Who makes StratLab" can be set in the service's settings, so no Admin click is needed;
an Admin choice still wins."""
import json

from app import db, growth, site_maker
from app.config import settings


def test_growth_on_presets_the_switches_and_admin_still_wins(monkeypatch):
    monkeypatch.setattr(settings, "GROWTH_ON", "emails, weekly_index")
    monkeypatch.setattr(db, "get_setting", lambda k: None)
    assert growth.flags() == {"emails": True, "weekly_index": True}
    monkeypatch.setattr(db, "get_setting", lambda k: json.dumps({"emails": False}))
    assert growth.flags() == {"emails": False, "weekly_index": True}        # Admin turned emails off: off
    monkeypatch.setattr(settings, "GROWTH_ON", "")
    monkeypatch.setattr(db, "get_setting", lambda k: None)
    assert growth.flags() == {"emails": False, "weekly_index": False}       # unset: as before


def test_maker_from_settings_when_admin_holds_no_name(monkeypatch):
    monkeypatch.setattr(settings, "MAKER_NAME", "Prakul Bansal")
    monkeypatch.setattr(settings, "MAKER_BACKGROUND", "PGP (MBA) candidate.")
    monkeypatch.setattr(db, "get_setting", lambda k: None)
    assert site_maker.maker()["name"] == "Prakul Bansal" and site_maker.maker()["background"] == "PGP (MBA) candidate."
    monkeypatch.setattr(db, "get_setting", lambda k: json.dumps({"name": "Typed in Admin", "background": "b"}))
    assert site_maker.maker()["name"] == "Typed in Admin"
    monkeypatch.setattr(settings, "MAKER_NAME", "")
    monkeypatch.setattr(db, "get_setting", lambda k: None)
    assert site_maker.maker()["name"] == "" and site_maker.public() is None
