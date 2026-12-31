"""The engine block, main bearing caps and the bearings the crank and cam turn in.

Everything here is in the engine frame, z = 0 at the middle of the first throw. The bores, decks,
bearing housings, lifter bores and bolt holes are placed by the same dimensions that place the moving
parts. The outside is a plain shape of about the right size, marked estimated in the data.
"""

from __future__ import annotations

from functools import partial

import build123d as b
import numpy as np

from .castings import MM, between, bolts, rows
from .ends import starter_pad
from .kinematics import VALVES, Mechanism
from .oiling import pan_bolt_holes, pump_bolt_holes
from .solids import box, hex_y, prism, rod_y, rod_z

LONG = 40  # further than any cut needs to reach
SIDES = (1, -1)  # driver, passenger


def mains(m: Mechanism) -> list[float]:
    """The middle of each main bearing along the crank, front to rear."""
    step = m.spec["block.bore_spacing"]
    return [step / 2 - k * step for k in range(round(m.spec["block.cylinders"]) // 2 + 1)]


def housing(m: Mechanism, k: int) -> float:
    """Radius of the block's hole for cam bearing k. They step down toward the middle one."""
    last = len(mains(m)) - 1
    return m.spec[f"block.cam_housing_{min(k, last - k) + 1}"] / 2


def faces(m: Mechanism) -> dict[str, float]:
    """Where the block's flat ends are, along the crank."""
    s, spots = m.spec, mains(m)
    half = s["crank.main_journal_width"] / 2
    rear = spots[-1] - half - s["block.rear_reach"]
    return {
        "timing": spots[0] + half + s["block.front_gap"], "seal": spots[-1] - half - s["block.end_gap"],
        "rear": rear, "front": rear + s["block.length"],
    }


def on_bank(m: Mechanism, side: int, shape):
    """From the frame of a bank's first bore, which the passenger side counts from the rear."""
    placed = b.Pos(0, 0, m.bore_z) * b.Rot(0, 0, -m.bank) * shape
    step = m.spec["block.bore_spacing"] * (round(m.spec["block.cylinders"]) // 2 - 1)
    return placed if side > 0 else b.Pos(0, 0, -step) * b.Rot(0, 180, 0) * placed


def _outline(m: Mechanism) -> list[tuple[float, float]]:
    """The section across the crank, clockwise from the top of the valley."""
    s = m.spec
    deck = s["block.deck_height"]
    at = lambda x, y: tuple(map(float, m.to_engine([[x, y]], 0)[0][:2]))  # noqa: E731
    out, wall = s["block.deck_outboard"], s["block.bank_wall"]
    inner = at(-s["head.deck_inboard"], deck)
    half = [
        (inner[0], s["block.valley"]), inner, at(out, deck), at(out, deck - wall),
        (s["block.skirt_half_width"], -s["block.skirt_top"]), (s["block.skirt_half_width"], -s["block.skirt_depth"]),
    ]
    return half + [(-x, y) for x, y in reversed(half)]


def _bank_end(m: Mechanism, side: int, start: float, end: float) -> b.Part:
    """The top of one bank, carried forward past the timing face to hold the end of its deck."""
    s = m.spec
    deck = s["block.deck_height"]
    slab = box(-s["head.deck_inboard"], s["block.deck_outboard"], deck - s["block.bank_end_depth"], deck, end - start)
    return b.Pos(0, 0, (start + end) / 2) * b.Rot(0, 0, -side * m.bank) * (slab if side > 0 else b.Rot(0, 180, 0) * slab)


def block(m: Mechanism) -> b.Part:
    from . import closeout  # it needs this module too

    s, at, spots = m.spec, faces(m), mains(m)
    deck, step = s["block.deck_height"], s["block.bore_spacing"]
    middle, long = (at["timing"] + at["rear"]) / 2, at["timing"] - at["rear"]
    shape = prism(_outline(m), long, middle)
    # The banks are staggered, so the driver side reaches further forward.
    ends = {1: at["front"], -1: at["front"] - s["block.bank_offset"]}
    add = [_bank_end(m, side, at["timing"], end) for side, end in ends.items() if end > at["timing"]]
    boss = s["block.bolt_boss"] / 2
    for shape_name, (x, y, z) in bolts(m):
        if shape_name != "head_bolt_edge" and z > 0:
            add.append(on_bank(m, 1, b.Pos(x, 0, z) * rod_y(boss, deck - s["block.bolt_boss_depth"], deck)))
    # Ribs outside each bulkhead, and the flange the transmission bolts to.
    outline = _outline(m)
    rib = s["block.rib"]
    (x0, y0), (x1, y1) = outline[3], outline[4]
    for z in spots:
        for side in SIDES:
            points = [(side * x0, y0), (side * (x0 + rib), y0), (side * (x1 + rib), y1), (side * (x1 + rib), -s["block.skirt_depth"]), (side * x1, -s["block.skirt_depth"]), (side * x1, y1)]
            add.append(prism(points if side > 0 else points[::-1], s["block.rib_width"], z))
    half, low, high = s["block.flange_half_width"], -s["block.skirt_depth"], s["block.flange_top"]
    flange = [(half, s["block.flange_waist"]), (half * s["block.flange_taper"], high), (-half * s["block.flange_taper"], high), (-half, s["block.flange_waist"]),
              (-half, 0), (-s["block.skirt_half_width"], low), (s["block.skirt_half_width"], low), (half, 0)]
    add.append(prism(flange, s["block.flange_thickness"], at["rear"] + s["block.flange_thickness"] / 2))
    rail = s["block.pan_rail"]
    for side in SIDES:
        x = side * (s["block.skirt_half_width"] + rib / 2)
        add.append(box(min(x, 0), max(x, 0), low, low + rail, long, middle))
    pad, cuts = starter_pad(m)
    shape = shape + add + pad

    # Crankcase: open below, with a bay for each throw between the bulkheads.
    web, bay = s["block.bulkhead"], s["block.bay"]
    for front, rear in zip(spots, spots[1:]):
        width, z = front - rear - web, (front + rear) / 2
        cuts += [rod_z(bay, width, z=z), box(-bay, bay, -LONG, 0, width, z)]
    slot = s["main_cap.half_width"] + s["main_cap.side_gap"]
    cuts.append(box(-slot, slot, -LONG, 0, LONG, at["seal"] + LONG / 2))
    cuts.append(rod_z(s["block.main_housing"] / 2, LONG))
    for z in (at["seal"] - LONG / 2,):  # room for the crank's flange and the seal around it
        cuts += [rod_z(s["block.seal_opening"] / 2, LONG, z=z), box(-s["block.seal_opening"] / 2, s["block.seal_opening"] / 2, -LONG, 0, LONG, z)]
    cam = tuple(map(float, m.to_engine(m.cam_center, 0)[0][:2]))
    for k, z in enumerate(spots):
        cuts.append(rod_z(housing(m, k), step, *cam, z))
    cuts.append(rod_z(s["block.cam_opening"] / 2, LONG, *cam, at["seal"] - LONG / 2))
    shape -= cuts

    # Each bank, in the frame of its first bore.
    lifter, pocket = (s["lifter.body"] + s["block.lifter_clearance"]) / 2, s["block.lifter_pocket"] / 2
    sleeves, cuts = [], []
    low = deck - s["block.bore_length"]
    for side in SIDES:
        for z in rows(m):
            sleeves.append(on_bank(m, side, b.Pos(0, 0, z) * rod_y(s["block.bore"] / 2 + s["block.sleeve"], low, low + s["block.sleeve_shown"])))
            cuts.append(on_bank(m, side, b.Pos(0, 0, z) * rod_y(s["block.bore"] / 2, low - s["block.sleeve"], deck + 1)))
            for v in VALVES:
                spot = b.Pos(float(m.cam_center[0]), 0, z + m.lifter_z[v] - m.bore_z)
                cuts.append(on_bank(m, side, spot * rod_y(lifter, float(m.cam_center[1]), s["block.lifter_top"] + 1)))
        for one, two in zip(rows(m)[::2], rows(m)[1::2]):
            x = float(m.cam_center[0])
            z0, z1 = one + s["block.pocket_end"], two - s["block.pocket_end"]
            cuts.append(on_bank(m, side, box(x - pocket, x + pocket, s["block.lifter_top"], deck + 1, z0 - z1, (z0 + z1) / 2)))
        for name, (x, y, z) in bolts(m):
            size, length = _bolt(m, name)
            deep = y - length - s["block.hole_end"]
            cuts.append(on_bank(m, side, b.Pos(x, 0, z) * rod_y(size / 2 + s["head.thread_gap"], deep, deck + 1)))
    for shape_name, spot, turn, _ in cap_bolts(m):
        size, length = _cap_bolt(m, shape_name)
        hole = rod_y(size / 2 + s["head.thread_gap"], -length - s["block.hole_end"], 0)
        cuts.append(b.Pos(*spot) * b.Rot(0, 0, turn) * hole)
        if shape_name == "cap_bolt_side":
            cuts.append(b.Pos(*spot) * b.Rot(0, 0, turn) * rod_y(s["block.side_bolt_face"] / 2, 0, 2))
    cuts += pump_bolt_holes(m, s["head.thread_gap"]) + pan_bolt_holes(m) + closeout.block_cuts(m)
    plug = s["block.core_plug"] / 2
    for side in SIDES:
        for z in between(m)[1:-1]:
            cuts.append(on_bank(m, side, b.Pos(s["block.deck_outboard"] - s["block.core_plug_depth"], deck - s["block.core_plug_down"], z) * b.Rot(0, 0, -90) * rod_y(plug, 0, 1)))
    return shape + sleeves - cuts


def _bolt(m: Mechanism, name: str) -> tuple[float, float]:
    """Diameter and length of a head bolt, inches."""
    s, which = m.spec, name.removeprefix("head_bolt_")
    if which == "edge":
        return s["head_bolt.edge_size"] / MM, s["head_bolt.edge_length"] / MM
    return s["head_bolt.size"] / MM, s[f"head_bolt.{which}"] / MM


# ------------------------------------------------------------------ main caps


def _cap_bolt(m: Mechanism, name: str) -> tuple[float, float]:
    s, which = m.spec, name.removeprefix("cap_bolt_")
    return s["main_cap.side_size" if which == "side" else "main_cap.size"] / MM, s[f"main_cap.{which}_length"] / MM


def cap_bolts(m: Mechanism) -> list[tuple[str, tuple[float, float, float], float, int]]:
    """Every main cap bolt: shape, the point under its head, how far it is turned from pointing up, and its cap."""
    s, out = m.spec, []
    for k, z in enumerate(mains(m), 1):
        for side in SIDES:
            for which in ("inner", "outer"):
                out.append((f"cap_bolt_{which}", (side * s[f"main_cap.{which}"], -s["main_cap.seat"], z), 180, k))
            out.append(("cap_bolt_side", (side * s["main_cap.side_seat"], -s["main_cap.side_height"], z), -side * 90, k))
    return out


def main_cap(m: Mechanism) -> b.Part:
    """z = 0 at its middle, the split with the block at y = 0."""
    s = m.spec
    half, seat, width = s["main_cap.half_width"], s["main_cap.seat"], s["main_cap.width"]
    side = [(half, 0), (half, -s["main_cap.shoulder"]), (s["main_cap.foot"], -seat), (s["main_cap.keel"], -seat), (s["main_cap.keel"], -s["main_cap.depth"])]
    shape = prism(side + [(-x, y) for x, y in reversed(side)], width)
    cuts = [rod_z(s["block.main_housing"] / 2, 2 * width)]
    for name, (x, y, _), turn, k in cap_bolts(m):
        if k == 1:
            size, length = _cap_bolt(m, name)
            gap = s["head.thread_gap"] if name == "cap_bolt_side" else s["main_cap.hole_gap"]
            cuts.append(b.Pos(x, y, 0) * b.Rot(0, 0, turn) * rod_y(size / 2 + gap, -length - s["block.hole_end"], 1))
    return shape - cuts


def cap_bolt(m: Mechanism, which: str) -> b.Part:
    """Origin under the bolt's head, which points up +Y. Threads are drawn smooth."""
    s = m.spec
    size, length = _cap_bolt(m, which)
    kind = "side_" if which == "side" else ""
    thick, tall = s["head_bolt.flange_thickness"], s["main_cap.outer_hex_height" if which == "outer" else f"main_cap.{kind}hex_height"]
    shape = rod_y(size / 2, -length, 0) + rod_y(s[f"main_cap.{kind}flange"] / 2, 0, thick)
    if which == "outer":  # a stud tip for the windage tray
        shape += rod_y(s["main_cap.stud_size"] / MM / 2, thick, thick + tall + s["main_cap.stud_length"])
    return shape + hex_y(s[f"main_cap.{kind}hex"], thick, thick + tall)


# ------------------------------------------------------------------- bearings


def main_bearing(m: Mechanism) -> b.Part:
    """One half shell, on the +Y side. Two make a bearing."""
    s = m.spec
    width, outer = s["main_bearing.width"], s["block.main_housing"] / 2
    ring = rod_z(outer, width) - rod_z((s["crank.main_journal"] + s["main_bearing.clearance"]) / 2, 2 * width)
    return ring & box(-LONG, LONG, 0, LONG, 2 * width)


def cam_bearing(m: Mechanism, k: int) -> b.Part:
    """The front bearing is number 0, and shares its size with the rear one."""
    s = m.spec
    width = s["cam_bearing.width"]
    return rod_z(housing(m, k), width) - rod_z((s["cam.journal"] + s["cam_bearing.clearance"]) / 2, 2 * width)


MAKERS = {"block": block, "main_cap": main_cap, "main_bearing": main_bearing} | {
    f"cap_bolt_{which}": partial(cap_bolt, which=which) for which in ("inner", "outer", "side")
} | {f"cam_bearing_{k + 1}": partial(cam_bearing, k=k) for k in range(3)}
