"""feat112: /.well-known/assetlinks.json (Digital Asset Links for the Android app, a Trusted Web Activity)."""
from fastapi.testclient import TestClient

from app import main

FP1 = ":".join(["AB"] * 32)
FP2 = ":".join(["0f"] * 32)


def get(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("ANDROID_SHA256_FINGERPRINTS", raising=False)
    else:
        monkeypatch.setenv("ANDROID_SHA256_FINGERPRINTS", value)
    return TestClient(main.app).get("/.well-known/assetlinks.json")


def test_names_the_package_and_has_no_fingerprint_until_the_owner_sets_one(monkeypatch):
    r = get(monkeypatch, None)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    (e,) = r.json()
    assert e["relation"] == ["delegate_permission/common.handle_all_urls"]
    assert e["target"] == {"namespace": "android_app", "package_name": "studio.stratlab.app", "sha256_cert_fingerprints": []}


def test_fingerprints_come_from_the_env_var_comma_separated_upper_cased(monkeypatch):
    r = get(monkeypatch, f" {FP1} , {FP2},{FP1}")
    assert r.json()[0]["target"]["sha256_cert_fingerprints"] == [FP1, FP2.upper()]


def test_a_malformed_fingerprint_is_dropped_not_served(monkeypatch):
    r = get(monkeypatch, f"not-a-fingerprint,AB:CD,{FP1}")
    assert r.json()[0]["target"]["sha256_cert_fingerprints"] == [FP1]


def test_head_is_answered_too(monkeypatch):
    monkeypatch.delenv("ANDROID_SHA256_FINGERPRINTS", raising=False)
    assert TestClient(main.app).head("/.well-known/assetlinks.json").status_code == 200
