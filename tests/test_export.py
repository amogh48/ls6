"""The committed GLB is current and carries everything the viewer needs."""

import re

import numpy as np

from ls6 import export
from ls6.spec import CONFIDENCE


def test_glb_matches_its_sources(model):
    assert model.info["sourceHash"] == export.source_hash(), "run `uv run ls6-build`"


def test_every_part_has_motion_label_and_dimensions(model):
    ids = {p["id"] for p in model.info["parts"]}
    assert ids == set(model.nodes)
    for p in model.info["parts"]:
        assert p["label"] and p["group"] and re.fullmatch(r"#[0-9a-f]{6}", p["color"])
        assert not set(p["dims"]) & set(p["shape"])
        for key in p["dims"] + p["shape"]:
            d = model.info["dims"][key]
            assert d["confidence"] in ("published", "calculated", "estimated")
            assert all(s in model.info["sources"] for s in d["source"])


def test_channels_cover_the_cycle(model):
    period = model.info["cycle"]["period"]
    for c in model.info["channels"]:
        values = np.array(c["values"])
        assert len(values) == period + 1 and np.isfinite(values).all()


def test_exploded_offsets_stack_outside_the_motion(model):
    """Offsets go on a parent node that the animation never drives."""
    nodes = model.doc["nodes"]
    for part, i in model.nodes.items():
        parents = [n for n in nodes if i in n.get("children", ())]
        assert len(parents) == 1 and parents[0]["extras"]["offset"] == part
    driven = {c["target"]["node"] for c in model.doc["animations"][0]["channels"]}
    assert driven <= set(model.nodes.values())


def test_glb_fits_the_download_budget():
    assert (export.MODELS / "ls6.glb").stat().st_size <= export.SIZE_LIMIT


def test_no_dimension_is_left_out_of_the_viewer(model, mech):
    """Each part lists everything its shape was made from, so estimates cannot hide."""
    listed = {k for p in model.info["parts"] for k in p["dims"] + p["shape"]}
    assert listed == set(mech.spec.dims) == set(model.info["dims"])
    rod = next(p for p in model.info["parts"] if p["id"] == "rod")
    assert "rod.beam_flange" in rod["shape"]
    assert set(model.info["confidence"]) == set(CONFIDENCE)
