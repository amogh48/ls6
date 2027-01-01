"""The committed GLB is current and carries everything the viewer needs."""

import re

import numpy as np
import pytest
from scipy.spatial import cKDTree

from ls6 import export, parts
from ls6.glb import METERS, mesh_shape, pack
from ls6.layout import Engine, shape_of
from ls6.spec import CONFIDENCE


def test_glb_matches_its_sources(model):
    assert model.info["sourceHash"] == export.source_hash(), "run `uv run ls6-build`"


def test_every_part_has_motion_label_and_dimensions(model):
    cylinders = [c["id"] for c in model.info["sets"]["items"]]
    assert cylinders == list("12345678")
    drawn = {(p["id"], c) for p in model.info["parts"] for c in ([None] if p["shared"] else cylinders)}
    assert drawn == set(model.nodes)
    assert {p["id"] for p in model.info["parts"] if p["shared"]} == {
        "crank", "cam", "cam_bearings", "block", "main_caps", "cap_bolts", "upper_bearings", "lower_bearings", "intake",
        "reluctor", "crank_sprocket", "cam_sprocket", "cam_sprocket_bolts", "chain", "balancer", "crank_bolt", "flywheel", "flywheel_bolts",
        "starter", "starter_bolts",
        "oil_pump", "pump_inner", "pump_ring", "pump_bolts", "pickup", "windage_tray", "tray_nuts", "oil_pan", "oil_pan_bolts", "oil_filter",
        *(f"{p}{more}" for p in ("chain_damper", "front_cover", "rear_cover", "valley_cover") for more in ("", "_bolts")),
        "cam_plate", "cam_plate_bolts", "throttle_body", "throttle_bolts",
        "water_pump", "water_impeller", "water_pulley", "water_gaskets", "water_bolts", "thermostat_housing",
        *(f"{p}_{side}" for p in ("side_bolts", "head", "gasket", "head_bolts", "fuel_rail", "cover", "lifter_trays", "lifter_tray_bolts",
                                   "valve_cover", "valve_cover_bolts", "coil_bracket", "coil_bracket_bolts") for side in ("driver", "passenger")),
    }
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
    # The chain itself stays put. Its links, one level down, are what move.
    chain = model.nodes["chain", None]
    links = {i for i, parent in model.parent.items() if parent == chain}
    assert len(links) == 60 and links <= driven and chain not in driven
    assert driven - links <= set(model.nodes.values())


def test_copies_share_their_shape_and_motion(model):
    """What keeps eight cylinders inside the download budget."""
    for p in model.info["parts"]:
        if not p["shared"]:
            assert len({model.mesh_of(model.pieces(p["id"], c)[0][0]) for c in "12345678"}) == 1, p["id"]
    views = [v for v in model.doc["bufferViews"]]
    blobs = [model.blob[v["byteOffset"] : v["byteOffset"] + v["byteLength"]] for v in views]
    large = [x for x in blobs if len(x) > 1000]
    assert len(set(large)) == len(large)  # nothing is stored twice


@pytest.mark.long
def test_packing_keeps_every_triangle(model, mech):
    """Packing renumbers each shape's corners. Every triangle must still join the same three, facing the same way."""
    engine, seen = Engine(mech), set()

    def triangles(points, normals, corners):
        at = np.round(np.hstack([points, normals])).astype(np.int64)[corners.reshape(-1, 3).astype(np.int64)]
        turns = np.stack([np.roll(at, k, axis=1).reshape(len(at), -1) for k in range(3)])  # may start at any corner
        first = [min(range(3), key=lambda k: tuple(turns[k, i])) for i in range(len(at))]
        return sorted(map(tuple, turns[first, range(len(at))]))

    for part, info in mech.spec.raw["parts"].items():
        shapes = [p.shape for p in engine.pieces(part)] if info.get("shared") else [shape_of(part)]
        for shape, (node, _, _) in zip(shapes, model.pieces(part), strict=True):
            if shape in seen:
                continue
            seen.add(shape)
            made = pack(mesh_shape(parts.make(mech, shape), *export.MESH.get(shape, export.NORMAL)))
            prim = model.doc["meshes"][model.mesh_of(node)]["primitives"][0]
            stored = [model.read(prim["attributes"][k]) * full for k, full in (("POSITION", 32767), ("NORMAL", 127))]
            assert triangles(made.points, made.normals, made.triangles) == triangles(*stored, model.read(prim["indices"])), shape


def test_glb_fits_the_download_budget():
    assert (export.MODELS / "ls6.glb").stat().st_size <= export.SIZE_LIMIT


def test_no_dimension_is_left_out_of_the_viewer(model, mech):
    """Each part lists everything its shape was made from, so estimates cannot hide."""
    listed = {k for p in model.info["parts"] for k in p["dims"] + p["shape"]}
    assert listed == set(mech.spec.dims) == set(model.info["dims"])
    rod = next(p for p in model.info["parts"] if p["id"] == "rod")
    assert "rod.beam_flange" in rod["shape"]
    assert set(model.info["confidence"]) == set(CONFIDENCE)


@pytest.mark.parametrize("part, shape", [("cam", "cam_core"), ("piston", "piston"), ("pushrod_intake", "pushrod")])
def test_packing_keeps_the_shape(model, mech, part, shape):
    """Stored vertices are whole steps. The farthest-reaching shapes have the largest ones."""
    made = mesh_shape(parts.make(mech, shape), *export.MESH.get(shape, export.NORMAL)).points / METERS
    stored = model.mesh_points(model.pieces(part)[0][0])
    step = np.abs(made).max() / 32767
    assert step / 2 < 0.0003
    for one, two in ((made, stored), (stored, made)):
        assert cKDTree(one).query(two)[0].max() < step  # half a step along each axis
