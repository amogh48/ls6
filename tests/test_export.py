"""The committed GLB is current and carries everything the viewer needs."""

import re

import numpy as np

from ls6 import export
from ls6.spec import CONFIDENCE


def test_glb_matches_its_sources(model):
    assert model.info["sourceHash"] == export.source_hash(), "run `uv run ls6-build`"


def test_every_part_has_motion_label_and_dimensions(model):
    cylinders = [c["id"] for c in model.info["sets"]["items"]]
    assert cylinders == list("12345678")
    drawn = {(p["id"], c) for p in model.info["parts"] for c in ([None] if p["shared"] else cylinders)}
    assert drawn == set(model.nodes)
    assert {p["id"] for p in model.info["parts"] if p["shared"]} == {"crank", "cam"}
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
    """Offsets go on a parent node that the animation never drives, inside the cylinder's fixed frame."""
    nodes = model.doc["nodes"]
    for (part, cylinder), i in model.nodes.items():
        offset = model.parent[i]
        assert nodes[offset]["extras"] == {"offset": part} | ({"set": cylinder} if cylinder else {})
        assert not {"translation", "rotation"} & set(nodes[offset])
        frame = model.parent.get(offset)
        assert (frame is None) == (cylinder is None)
        assert frame is None or nodes[frame]["name"] == f"Cylinder {cylinder}"
    driven = {c["target"]["node"] for c in model.doc["animations"][0]["channels"]}
    assert driven <= set(model.nodes.values())


def test_copies_share_their_shape_and_motion(model):
    """What keeps eight cylinders inside the download budget."""
    for p in model.info["parts"]:
        if not p["shared"]:
            assert len({model.pieces(p["id"], c)[0][0] for c in "12345678"}) == 1, p["id"]
    views = [v for v in model.doc["bufferViews"]]
    blobs = [model.blob[v["byteOffset"] : v["byteOffset"] + v["byteLength"]] for v in views]
    large = [x for x in blobs if len(x) > 1000]
    assert len(set(large)) == len(large)  # nothing is stored twice


def test_glb_fits_the_download_budget():
    assert (export.MODELS / "ls6.glb").stat().st_size <= export.SIZE_LIMIT


def test_no_dimension_is_left_out_of_the_viewer(model, mech):
    """Each part lists everything its shape was made from, so estimates cannot hide."""
    listed = {k for p in model.info["parts"] for k in p["dims"] + p["shape"]}
    assert listed == set(mech.spec.dims) == set(model.info["dims"])
    rod = next(p for p in model.info["parts"] if p["id"] == "rod")
    assert "rod.beam_flange" in rod["shape"]
    assert set(model.info["confidence"]) == set(CONFIDENCE)
