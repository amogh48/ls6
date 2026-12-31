"""The red covers, read back from the exported GLB as someone standing at each fender sees them."""

import numpy as np
import pytest
from conftest import rotate

SIDES = {"driver": 1, "passenger": -1}
# Where each letter has ink and where it has none, as (across, up) shares of its own box. Turned round,
# upside down or mirrored, at least one of these comes out wrong.
INK = {
    "C": ([(0.08, 0.5), (0.6, 0.1), (0.6, 0.9)], [(0.9, 0.5), (0.5, 0.5)]),
    "O": ([(0.08, 0.5), (0.92, 0.5), (0.5, 0.1), (0.5, 0.9)], [(0.5, 0.5)]),
    "R": ([(0.08, 0.1), (0.08, 0.9), (0.5, 0.9), (0.9, 0.75), (0.85, 0.05)], [(0.4, 0.1), (0.5, 0.65)]),
    "V": ([(0.08, 0.95), (0.92, 0.95), (0.5, 0.05)], [(0.1, 0.1), (0.9, 0.1), (0.5, 0.9)]),
    "E": ([(0.08, 0.5), (0.6, 0.1), (0.6, 0.5), (0.6, 0.9)], [(0.6, 0.3), (0.6, 0.7), (0.98, 0.5)]),
    "T": ([(0.5, 0.1), (0.1, 0.9), (0.9, 0.9)], [(0.1, 0.4), (0.9, 0.4)]),
}


def seen(model, side, piece):
    """Triangles of one piece of a cover, from above and outside: across to the right, then up the page."""
    part, way = f"cover_{side}", SIDES[side]
    node, q, t = model.pieces(part)[piece]
    p = model.placed(part, 0, rotate(q, model.mesh_points(node)) + t)
    prim = model.doc["meshes"][model.mesh_of(node)]["primitives"][0]
    flat = np.c_[-way * p[:, 2], -way * p[:, 0]]  # facing the engine from this side, its front is on the left or the right
    return flat[model.read(prim["indices"]).reshape(-1, 3)]


def inked(triangles, point):
    a, b, c = (triangles[:, k] - point for k in range(3))
    turn = lambda p, q: p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]  # noqa: E731
    around = np.stack([turn(a, b), turn(b, c), turn(c, a)])
    return bool(((around > 0).all(axis=0) | (around < 0).all(axis=0)).any())


def letters(triangles):
    """The name split into connected shapes, left to right."""
    corners, index = np.unique(np.round(triangles.reshape(-1, 2), 4), axis=0, return_inverse=True)
    index, group = index.reshape(-1, 3), np.arange(len(corners))
    while True:
        low = group[index].min(axis=1)
        new = group.copy()
        np.minimum.at(new, index.ravel(), np.repeat(low, 3))
        if (new == group).all():
            break
        group = new
    owner = group[index[:, 0]]
    return sorted((triangles[owner == g] for g in np.unique(owner)), key=lambda t: t[..., 0].min())


@pytest.mark.parametrize("side", SIDES)
def test_the_name_reads_the_right_way(model, mech, side):
    lean = np.tan(np.radians(mech.spec["cover.slant"]))
    found = letters(seen(model, side, 1))
    assert len(found) == len("CORVETTE")
    for char, shape in zip("CORVETTE", found, strict=True):
        upright = shape - np.stack([lean * shape[..., 1], np.zeros(shape.shape[:2])], axis=-1)
        low, high = upright.min(axis=(0, 1)), upright.max(axis=(0, 1))
        for spots, want in zip(INK[char], (True, False), strict=True):
            for spot in spots:
                assert inked(upright, low + np.array(spot) * (high - low)) == want, (char, spot)


@pytest.mark.parametrize("side, end, open_ended", [("driver", "rear", True), ("passenger", "front", False)])
def test_each_cover_has_its_own_opening(model, mech, side, end, open_ended):
    """A keyhole slot for the fuel line on the left, a round hole for the oil filler on the right."""
    s, way = mech.spec, SIDES[side]
    red = seen(model, side, 0)
    x, along = s["cover.hole_x"], red[..., 0]
    right = along.max() - s["cover.hole_in"]  # both are at the reader's right, where the name ends
    assert not inked(red, (right, -x))
    assert inked(red, (along.min() + s["cover.hole_in"], -x))
    front = model.placed(f"cover_{side}", 0, model.points(f"cover_{side}"))[:, 2].max()
    from_front = front + way * right
    assert (from_front < s["cover.length"] / 2) == (end == "front")
    toward_edge = [inked(red, (right, -y)) for y in np.linspace(s["cover.inner_x"] + 0.05, x, 20)]
    assert any(toward_edge) != open_ended


def test_the_lettering_is_black_on_red(model, mech):
    for side in SIDES:
        colors = []
        for node, _, _ in model.pieces(f"cover_{side}"):
            prim = model.doc["meshes"][model.mesh_of(node)]["primitives"][0]
            colors.append(model.doc["materials"][prim["material"]]["pbrMetallicRoughness"]["baseColorFactor"][:3])
        (red, green, blue), black = colors
        assert red > 5 * max(green, blue) and max(black) < 0.02
