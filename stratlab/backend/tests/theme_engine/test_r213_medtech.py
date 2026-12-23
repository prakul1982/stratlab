"""R213 (the live US Medical devices deck): implants, monitors and supplies read through the hospitals lens (beds, ARPOB: 22 of 25 measures not
disclosed), with a segment page of one bar at 100%."""
import pytest

from app.theme_engine.contracts import LayerDef
from app.theme_engine.docs.sections import lens as DL
from app.theme_engine.lens import library as L


def _layer(name):
    return LayerDef(**{**{k: "" for k, v in LayerDef.model_fields.items() if v.is_required()}, "name": name})


@pytest.mark.parametrize("name, theme, family", [
    ("Implants and electrotherapy devices", "Medical devices", "medtech"), ("High-volume disposables and supplies", "Medical devices", "medtech"),
    ("Orthopedic and surgical device makers", "Medical devices", "medtech"), ("Home and wearable monitoring devices", "Medical devices", "medtech"),
    ("Diagnostic and genetic testing labs", "Medical devices", "hospitals"), ("Hospital and care facility operators", "Medical devices", "hospitals"),
    ("Hospital chains", "Hospitals", "hospitals"), ("Diagnostic chains", "Hospitals", "hospitals"),
    ("Analog and power integrated device makers", "Semiconductors", "semiconductors"), ("Clinical-stage biotechs", "Biotech", "pharma")])
def test_device_makers_are_read_as_device_makers_and_hospitals_as_hospitals(name, theme, family):
    assert L.family_for(_layer(name), theme)[0] == family


def test_the_family_measures_what_a_device_maker_files():
    d = L.raw("medtech")
    assert L.problems(d, "medtech.json") == [] and {"gross_margin", "rd_share", "inventory_days"} <= {k["id"] for k in d["kpis"]}
    assert not {"arpob", "occupancy", "beds"} & {k["id"] for k in d["kpis"]} and len(d["segments"]) == 6


def test_one_segment_is_no_mix(monkeypatch):
    seg = {"basis": "layers", "mix": [{"id": "devices", "name": "Medical devices", "share_ref": "s", "ref": "r"}], "companies": []}
    ctx = type("C", (), {"model": type("M", (), {"lens": type("Ln", (), {"segments": seg, "family": "medtech"})()})()})()
    monkeypatch.setattr(DL.refs, "usable", lambda m, r: True)
    monkeypatch.setattr(DL, "raw", lambda c, r: 100.0)
    monkeypatch.setattr(DL, "coverage", lambda c: {"ok": True, "n": 5, "of": 5, "share": 1.0, "spans": []})
    mix = next(b for b in DL.segment_blocks(ctx, "lens_") if "mix" in b.id)
    assert not mix.visual and "one segment, medical devices" in mix.rows[0]["spans"][0]["text"]
