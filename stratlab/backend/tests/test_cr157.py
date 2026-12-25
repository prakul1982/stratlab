"""cr157 (owner, 8 Dec: "creators ok"): the creator campaign's letter names each channel's topic, and no letter goes out with a gap."""
import json
from datetime import date

from app import outreach

CAMP = {"id": "c", "approved": "yes", "until": "2027-01-31", "subject": "s",
        "body": ["Hi {greeting}, we're StratLab. We follow your videos on {topic}.", "The StratLab team"],
        "to": [{"email": "A@x.in", "greeting": "Asha", "topic": "Supertrend backtests"},
               {"email": "b@x.in", "greeting": "Bina"}]}


def test_the_letter_names_the_topic_and_skips_a_person_without_one(monkeypatch):
    monkeypatch.setattr(outreach, "campaigns", lambda: [CAMP])
    q = outreach.queue(date(2026, 12, 9), {})
    assert [p["email"] for _, p in q] == ["a@x.in"]
    text = outreach.letter(CAMP, q[0][1])
    assert text.startswith("Hi Asha, we're StratLab. We follow your videos on Supertrend backtests.")
    assert "{" not in text and text.rstrip().endswith(outreach.OPT_OUT)


def test_campaigns_without_a_topic_field_are_unchanged():
    ca = {"body": ["Dear {greeting},"]}
    assert outreach.fillable(ca, {"greeting": "X"})
    assert outreach.letter(ca, {"greeting": "X"}).startswith("Dear X,")


def test_the_creator_campaign_is_approved_text_with_a_topic_for_everyone():
    camp = next(c for c in json.loads(outreach.LIST.read_text())["campaigns"] if c["id"] == "creators-pro-year")
    assert camp["approved"].startswith("2026-12-08") and camp["subject"] == "A free StratLab Pro year for your strategy videos"
    assert "No script and no obligation to post." in camp["body"][1]
    # Release 233: its people are the server's private setting, so what is held here is that nobody without a topic is written to
    assert "{topic}" in " ".join(camp["body"])
    assert outreach.fillable(camp, {"email": "a@x.in", "greeting": "Asha", "topic": "options"}) and not outreach.fillable(camp, {"email": "a@x.in", "greeting": "Asha"})
