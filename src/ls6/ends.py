"""The two ends of the crank and what bolts to them: balancer, sensor wheel, flywheel and starter.

Unless a shape says otherwise it is in the engine frame along the crank, z = 0 at the first throw, and
turns about the crank axis. The faces are placed from the block's own, by the figures a balancer
maker and a flywheel maker measure from.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b
import numpy as np

from .glb import MM
from .kinematics import Mechanism
from .solids import Arc, box, hex_y, prism, rod_y, rod_z, turned
from .timing import front, shoulder

LONG = 40  # further than any cut needs to reach


def tube(outside: float, inside: float, start: float, end: float) -> b.Part:
    """A ring about the crank axis, by its radii, between two places along it."""
    long, z = end - start, (start + end) / 2
    return rod_z(outside, long, z=z) - rod_z(inside, 2 * long, z=z)


def around(count: int, radius: float, start: float = 0, step: float = 0) -> list[tuple[float, float]]:
    """Points on a circle, evenly spaced unless told otherwise, from straight up."""
    turns = [math.radians(start + k * (step or 360 / count)) for k in range(count)]
    return [(radius * math.sin(a), radius * math.cos(a)) for a in turns]


def flanged_bolt(size: float, length: float, flange: float, thick: float, hexagon: float, tall: float) -> b.Part:
    """Origin under the head, which points up +Y. Threads are drawn smooth."""
    return rod_y(size / 2, -length, 0) + rod_y(flange / 2, 0, thick) + hex_y(hexagon, thick, thick + tall)


def small_bolt(m: Mechanism, group: str, which: str = "") -> b.Part:
    """An M6 or M8 bolt, with its size and length taken from the group of whatever it holds on."""
    s = m.spec
    size, long = s[f"{group}.{which}bolt_size"], s[f"{group}.{which}bolt_length"]
    head = lambda name: s[f"fastener.m{round(size)}_{name}"]  # noqa: E731
    return flanged_bolt(size / MM, long / MM, head("flange"), head("thick"), head("hex"), head("tall"))


def bolt_holes(m: Mechanism, group: str, spots, seat: float, way: int, gap: str = "head.thread_gap") -> list[b.Part]:
    """Along the crank from under each bolt's head, a little past its end. `way` is where the bolts point."""
    s = m.spec
    long = s[f"{group}.bolt_length"] / MM + s["block.hole_end"]
    r = s[f"{group}.bolt_size"] / MM / 2 + s[gap]
    return [rod_z(r, long, x, y, seat + way * long / 2) for x, y in spots]


# ------------------------------------------------------------- places along the crank


def bolt_face(m: Mechanism) -> float:
    """Where the crank bolt's head presses on the balancer."""
    return front(m) + m.spec["balancer.bolt_face"]


def crank_bolt_hole(m: Mechanism) -> b.Part:
    """In from the front of the crank. The bolt is long enough to reach through the front main."""
    s = m.spec
    long = s["balancer.bolt_length"] / MM + s["block.hole_end"]
    return rod_z(s["balancer.bolt_size"] / MM / 2 + s["head.thread_gap"], long, z=bolt_face(m) - long / 2)


def rear_journal(m: Mechanism) -> float:
    """The rear end of the last main journal."""
    s = m.spec
    return s["block.bore_spacing"] * (1 - round(s["block.cylinders"])) / 2 - s["crank.main_journal_width"] / 2


def block_rear(m: Mechanism) -> float:
    return rear_journal(m) - m.spec["block.rear_reach"]


def flange_face(m: Mechanism) -> float:
    """The rear face of the crank flange, which the flywheel sits on."""
    return block_rear(m) - m.spec["crank.flange_past_block"]


# ------------------------------------------------------------------- crank ends


def crank_end(m: Mechanism, which: str) -> b.Part:
    """The outer half of the first or last main journal, with what is beyond it. z = 0 at the half journal's middle."""
    s = m.spec
    half = s["crank.main_journal_width"] / 2
    journal = rod_z(s["crank.main_journal"] / 2, half)
    return _snout(m, journal, half) if which == "front" else _flange(m, journal, half)


def _snout(m: Mechanism, shape: b.Part, half: float) -> b.Part:
    s = m.spec
    start, long, r = half / 2, s["crank.snout_length"], s["crank.snout"] / 2
    shape += rod_z(r, long, z=start + long / 2)
    side, key = s["crank.key_width"] / 2, s["crank.key_length"]
    shape += box(-side, side, 0, r + s["crank.key_rise"], key, start + key / 2)
    return shape - b.Pos(0, 0, half / 2 - shoulder(m)) * crank_bolt_hole(m)


def _flange(m: Mechanism, shape: b.Part, half: float) -> b.Part:
    """The flange stands clear of the block's rear web on a neck just narrower than the journal."""
    s = m.spec
    start, end = -half / 2, flange_face(m) - rear_journal(m) - half / 2
    tip = end - s["crank.pilot_boss_length"]
    shape += rod_z(s["crank.neck"] / 2, start - end, z=(start + end) / 2)
    shape += rod_z(s["crank.flange"] / MM / 2, s["crank.flange_width"], z=end + s["crank.flange_width"] / 2)
    shape += rod_z(s["crank.pilot_boss"] / 2, end - tip, z=(end + tip) / 2)
    cuts = [rod_z(s["crank.main_drilling"] / 2, LONG), rod_z(s["crank.pilot_bore"] / MM / 2, 2 * s["crank.pilot_depth"], z=tip)]
    hole = s["crank.flange_bolt_size"] / MM / 2 + s["head.thread_gap"]
    return shape - cuts - [rod_z(hole, 2 * s["crank.flange_width"], x, y, end) for x, y in flange_spots(m)]


def flange_spots(m: Mechanism) -> list[tuple[float, float]]:
    return around(round(m.spec["crank.flange_bolts"]), m.spec["crank.flange_bolt_circle"] / 2)


# ------------------------------------------------------------------ sensor wheel


def reluctor(m: Mechanism) -> b.Part:
    """The 24x wheel, against the last crank web. z = 0 at its rear face, the sensor's zero at the top.

    Its two rows of teeth fill each other's gaps, so a sensor over both sees one on whenever the
    other is off. Each 15 degrees starts and ends the same way, whether its tooth is wide or narrow.
    """
    s = m.spec
    n, tip = round(s["reluctor.teeth"]), s["reluctor.outside"] / 2
    root, bore, width, row = tip - s["reluctor.tooth"], s["reluctor.bore"] / 2, s["reluctor.width"], s["reluctor.row"]
    order = [int(k) for k in s["reluctor.order"].split("-")]
    if len(order) != n or {*order} != {s["reluctor.wide"], s["reluctor.narrow"]}:
        raise ValueError("the tooth order must name every tooth, wide or narrow")
    slot, shape = 360 / n, tube(bore + s["reluctor.hub"], bore, 0, width) + tube(root, root - s["reluctor.rim"], 0, width)
    shape += tube(root, bore, (width - s["reluctor.web"]) / 2, (width + s["reluctor.web"]) / 2)
    for z, off in ((width - row / 2, 0), (row / 2, 1)):
        outline = []
        for k, wide in enumerate(order):  # against the crank's rotation, so they pass a sensor in turn
            start, turn = 90 + k * slot, slot - wide
            low, high = (start + turn, start + slot) if off == 0 else (start, start + turn)
            outline += [Arc((0, 0), root, start, low)] * (low > start) + [Arc((0, 0), tip, low, high)]
            outline += [Arc((0, 0), root, high, start + slot)] * (high < start + slot)
        shape += prism(outline, row, z) - rod_z(root - s["reluctor.rim"], LONG)
    count, step = round(s["reluctor.holes"]), s["reluctor.hole_step"]
    for x, y in around(count, s["reluctor.hole_circle"] / 2, 180 - step * (count - 1) / 2, step):
        shape -= rod_z(s["reluctor.hole"] / 2, LONG, x, y)
    return shape


# --------------------------------------------------------------------- balancer


def _grooves(m: Mechanism, which: str, ribs: int) -> list[float]:
    s = m.spec
    return [front(m) + s[f"balancer.{which}_forward"] + k * s["balancer.rib_pitch"] / MM for k in range(ribs)]


def ring_ends(m: Mechanism) -> tuple[float, float, float]:
    """The back and front edges of the balancer's outer ring, and how far its last groove is from the front one."""
    last = _grooves(m, "six_rib", 6)[-1]
    edge = bolt_face(m) + m.spec["balancer.edge_forward"]
    return _grooves(m, "four_rib", 4)[0] - (edge - last), edge, edge - last


def balancer_ring(m: Mechanism) -> b.Part:
    """The heavy outer ring. Both belts run in grooves cut straight into it."""
    s = m.spec
    back, edge, lip = ring_ends(m)
    inside, neck = s["balancer.ring"] / 2, s["balancer.neck"] / 2
    deep, half = s["balancer.groove_depth"], (s["balancer.rib_pitch"] / MM - s["balancer.groove_land"]) / 2
    floor = half - deep * math.tan(math.radians(s["balancer.groove_angle"] / 2))
    outline = [(inside, back)]
    for which, ribs in (("four_rib", 4), ("six_rib", 6)):
        r, spots = s[f"balancer.{which}"] / 2, _grooves(m, which, ribs)
        outline += [] if which == "four_rib" else [(neck, spots[0] - lip)]
        outline.append((r, spots[0] - lip))
        for z in spots:
            outline += [(r, z - half), (r - deep, z - floor), (r - deep, z + floor), (r, z + half)]
        outline.append((r, spots[-1] + lip))
        outline += [(neck, spots[-1] + lip)] if which == "four_rib" else []
    return b.Rot(90, 0, 0) * turned([*outline, (inside, edge)])


def balancer_rubber(m: Mechanism) -> b.Part:
    s = m.spec
    back, outside = ring_ends(m)[0], s["balancer.ring"] / 2
    return tube(outside, outside - s["balancer.rubber"], back, back + s["balancer.rim_width"])


def balancer_hub(m: Mechanism) -> b.Part:
    """Pressed on the snout until it meets the timing sprocket, and held by the crank bolt."""
    s = m.spec
    start, end, back = shoulder(m) + s["sprocket.crank_length"], bolt_face(m), ring_ends(m)[0]
    rim, face = s["balancer.ring"] / 2 - s["balancer.rubber"], end - s["balancer.web_back"]
    shape = rod_z(s["balancer.hub"] / 2, end - start, z=(start + end) / 2)
    shape += tube(rim, rim - s["balancer.rim"], back, back + s["balancer.rim_width"])
    shape += rod_z(rim, s["balancer.web"], z=face - s["balancer.web"] / 2)
    shape -= rod_z(s["crank.snout"] / 2, LONG)
    spots = around(round(s["balancer.puller_holes"]), s["balancer.puller_circle"] / 2)
    return shape - [rod_z(s["balancer.puller_size"] / MM / 2, LONG, x, y) for x, y in spots]


def crank_bolt(m: Mechanism) -> b.Part:
    s = m.spec
    return flanged_bolt(s["balancer.bolt_size"] / MM, s["balancer.bolt_length"] / MM, s["balancer.bolt_flange"],
                        s["balancer.bolt_flange_thickness"], s["balancer.bolt_hex"], s["balancer.bolt_head"])


# --------------------------------------------------------------------- flywheel


def gear(m: Mechanism, teeth: int, tip: float, width: float, slack: float, z=0.0) -> b.Part:
    """A straight-sided gear, with a tooth at the top. `slack` is what each tooth gives up for backlash."""
    s = m.spec
    per_inch = s["flywheel.gear_pitch"]
    pitch, root = teeth / per_inch / 2, teeth / per_inch / 2 - s["flywheel.gear_root"]
    lean = math.tan(math.radians(s["flywheel.gear_flank"]))
    thick = math.pi / per_inch / 2 - slack
    half = lambda r: thick / 2 + (pitch - r) * lean  # noqa: E731
    outline = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth
        for x, y in ((half(root), root), (half(tip), tip), (-half(tip), tip), (-half(root), root)):
            outline.append((x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)))
    return prism(outline, width, z)


def flywheel(m: Mechanism) -> b.Part:
    """Flat, on the crank flange. Its front is where the ring gear starts, so the starter comes at it from the engine's side."""
    s = m.spec
    face, thick = flange_face(m), s["flywheel.thickness"]
    shape = tube(s["flywheel.ring_seat"] / 2, (s["crank.pilot_boss"] + s["flywheel.center_gap"]) / 2, face - thick, face)
    hole = s["crank.flange_bolt_size"] / MM / 2 + s["head.thread_gap"]
    return shape - [rod_z(hole, 4 * thick, x, y, face) for x, y in flange_spots(m)]


def ring_gear(m: Mechanism) -> b.Part:
    s = m.spec
    wide = s["flywheel.ring_width"]
    z = flange_face(m) - wide / 2
    return gear(m, round(s["flywheel.teeth"]), s["flywheel.ring_gear"] / 2, wide, s["flywheel.gear_backlash"], z) - rod_z(s["flywheel.ring_seat"] / 2, 4 * wide, z=z)


def flywheel_bolt(m: Mechanism) -> b.Part:
    s = m.spec
    return flanged_bolt(s["crank.flange_bolt_size"] / MM, s["flywheel.bolt_length"], s["flywheel.bolt_flange"],
                        s["head_bolt.flange_thickness"], s["flywheel.bolt_hex"], s["flywheel.bolt_head"])


# ---------------------------------------------------------------------- starter


def starter_spot(m: Mechanism) -> np.ndarray:
    """The starter's axis, seen from the front. It is on the passenger side, below the crank."""
    a = math.radians(m.spec["starter.angle"])
    return m.spec["starter.offset"] * np.array([-math.cos(a), -math.sin(a)])


def pinion_ends(m: Mechanism) -> tuple[float, float]:
    """The rear and front of the pinion at rest, just ahead of the ring gear."""
    rear = flange_face(m) + m.spec["starter.rest_gap"]
    return rear, rear + m.spec["starter.pinion_width"]


def nose_ends(m: Mechanism) -> tuple[float, float]:
    rear = pinion_ends(m)[1] + m.spec["starter.shaft_shown"]
    return rear, rear + m.spec["starter.nose_length"]


def starter_bolts(m: Mechanism) -> list[tuple[str, tuple[float, float, float], float]]:
    """Each bolt: its shape, the point under its head from the starter's axis, and its length. Inboard, then outboard."""
    s, z = m.spec, block_rear(m) + m.spec["starter.bolt_ahead"]
    out = []
    for which, x in (("long", s["starter.bolt_inboard"]), ("short", -s["starter.bolt_outboard"])):
        long = s[f"starter.{which}_bolt"] / MM
        out.append((f"starter_bolt_{which}", (x, s["starter.pad_above"] + s["starter.bolt_grip"] - long, z), long))
    return out


def starter(m: Mechanism) -> b.Part:
    """Motor, solenoid and nose. x and y are from its own axis, z is the engine's.

    The nose carries on over the pinion to the two bolts, and is open toward the ring gear.
    """
    s, (rear, nose) = m.spec, nose_ends(m)
    r, top, ear = s["starter.nose"] / 2, s["starter.pad_above"], s["starter.ear"]
    end, cap = pinion_ends(m)[0] + s["starter.length"] / MM, s["starter.cap"]
    middle, long = (rear + nose) / 2, nose - rear
    shape = rod_z(r, long, z=middle) + box(-r, r, 0, top, long, middle)
    room = pinion_radius(m) + s["starter.pinion_room"]
    cuts = [rod_z(room, LONG, z=rear - LONG / 2), box(-room, room, -LONG, 0, LONG, rear - LONG / 2)]
    for _, (x, y, z), length in starter_bolts(m):
        shape += b.Pos(x, 0, z) * rod_y(ear, y, top)
        shape += box(min(x, 0), max(x, 0), max(y, 0), top, 2 * ear, z)
        cuts.append(b.Pos(x, 0, z) * rod_y(s["starter.bolt_size"] / MM / 2 + s["main_cap.hole_gap"], y - 1, y + length))
        cuts.append(b.Pos(x, 0, z) * rod_y(ear + s["main_cap.hole_gap"], y - 2, y))  # room for the bolt's head
    motor = s["starter.motor"] / 2
    shape += rod_z(motor, end - cap - nose, z=(end - cap + nose) / 2) + rod_z(motor - s["starter.cap_step"], cap, z=end - cap / 2)
    # The solenoid sits beside the motor and is joined to it along its length.
    round_, a = s["starter.solenoid"] / 2, math.radians(90 + s["starter.solenoid_turn"])
    x, y = (motor + round_) * math.cos(a), (motor + round_) * math.sin(a)
    long = s["starter.solenoid_length"]
    shape += rod_z(round_, long, x, y, nose + long / 2)
    shape += b.Pos(0, 0, nose + long / 2) * b.Rot(0, 0, s["starter.solenoid_turn"]) * box(-round_ / 2, round_ / 2, motor / 2, motor + round_, long)
    shape += rod_z(s["starter.shaft"] / 2, nose - pinion_ends(m)[1], z=(nose + pinion_ends(m)[1]) / 2)
    return shape - cuts


def pinion_radius(m: Mechanism) -> float:
    """Its teeth reach as far past the pitch circle as the ring gear's."""
    s = m.spec
    return (s["starter.teeth"] / s["flywheel.gear_pitch"] + s["flywheel.ring_gear"] - s["flywheel.teeth"] / s["flywheel.gear_pitch"]) / 2


def pinion(m: Mechanism) -> b.Part:
    """Same frame as the starter."""
    rear, end = pinion_ends(m)
    return gear(m, round(m.spec["starter.teeth"]), pinion_radius(m), end - rear, 0, (rear + end) / 2)


def starter_bolt(m: Mechanism, which: str) -> b.Part:
    s = m.spec
    return flanged_bolt(s["starter.bolt_size"] / MM, s[f"starter.{which}_bolt"] / MM, s["starter.bolt_flange"],
                        s["head_bolt.flange_thickness"], s["starter.bolt_hex"], s["starter.bolt_head"])


def starter_pad(m: Mechanism) -> tuple[b.Part, list[b.Part]]:
    """What the block needs for the starter, in the engine frame: a pad with a flat underside, and what to cut away.

    The cuts are a notch in the transmission flange and two threaded holes.
    """
    s, (x0, y0) = m.spec, starter_spot(m)
    low, rear = y0 + s["starter.pad_above"], block_rear(m)
    edge, long = s["starter.pad_margin"], s["starter.pad_length"]
    outer = x0 - s["starter.bolt_outboard"] - edge
    pad = box(outer, -s["block.skirt_half_width"], low, low + s["starter.pad_height"], long, rear + long / 2)
    r = s["starter.bolt_size"] / MM / 2 + s["head.thread_gap"]
    deep = low + s["starter.bolt_grip"] + s["block.hole_end"]
    inner = x0 + s["starter.bolt_inboard"] + s["starter.ear"] + s["starter.notch_gap"]
    notch = box(outer - LONG, inner, low - LONG, low, 2 * long, rear)
    return pad, [notch] + [b.Pos(x0 + x, 0, z) * rod_y(r, low - 1, deep) for _, (x, _, z), _ in starter_bolts(m)]


MAKERS = {
    "crank_front": partial(crank_end, which="front"), "crank_rear": partial(crank_end, which="rear"), "reluctor": reluctor,
    "balancer_hub": balancer_hub, "balancer_rubber": balancer_rubber, "balancer_ring": balancer_ring, "crank_bolt": crank_bolt,
    "flywheel": flywheel, "ring_gear": ring_gear, "flywheel_bolt": flywheel_bolt, "starter": starter, "pinion": pinion,
} | {f"starter_bolt_{which}": partial(starter_bolt, which=which) for which in ("long", "short")}
