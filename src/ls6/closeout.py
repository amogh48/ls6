"""What closes the engine, and what lights it: covers, small parts behind them, ignition and throttle body.

Shapes at the front and rear are in the engine frame along the crank, z = 0 at the first throw. Shapes
on a bank are in the bank frame, along the crank from the bank's first bore, and serve either bank.
A plug, coil or wire is drawn once and placed on every cylinder by kinematics.py.

Outside shapes were drawn by eye from photos, so nearly all of this is marked estimated in the data.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b
import numpy as np

from . import block, timing
from .castings import between, cover_face, rounded, rows, valve_cover_spots, valve_cover_top
from .covers import Panel, throttle_flange, throttle_seat, throttle_spots
from .ends import block_rear, bolt_holes, small_bolt, tube
from .glb import MM
from .kinematics import VALVES, Mechanism
from .oiling import pan_bolt_holes, rail
from .solids import Arc, box, hex_y, prism, rod_y, rod_z, turned

LONG = 40  # further than any cut needs to reach
SIDES = (1, -1)  # driver, passenger


def both_sides(m: Mechanism, group: str, names) -> list[tuple[float, float]]:
    """Points listed for the driver side, and the same ones mirrored."""
    s = m.spec
    return [(side * s[f"{group}.{n}_x"], s[f"{group}.{n}_y"]) for n in names for side in SIDES]


def cam_height(m: Mechanism) -> float:
    return m.spec["cam.cam_to_crank"]


# -------------------------------------------------------- behind the front cover


def cam_plate_spots(m: Mechanism) -> list[tuple[float, float]]:
    r, y = m.spec["cam_plate.bolt_circle"] / 2 * math.sqrt(1 / 2), cam_height(m)
    return [(side * r, y + up * r) for up in SIDES for side in SIDES]


def cam_plate_seat(m: Mechanism) -> float:
    return timing.floor(m) + m.spec["cam_plate.thickness"]


def cam_plate(m: Mechanism) -> b.Part:
    """Bolted over the front of the cam's bore, so the cam cannot slide out. The sprocket's hub turns inside it."""
    s, face = m.spec, timing.floor(m)
    rounds = [b.Pos(*spot) * b.Edge.make_circle(s["cam_plate.corner"]) for spot in cam_plate_spots(m)]
    shape = b.Pos(0, 0, face) * b.extrude(b.make_hull(rounds), s["cam_plate.thickness"], dir=(0, 0, 1))
    shape -= rod_z(s["cam_plate.hole"] / 2, LONG, 0, cam_height(m))
    return shape - bolt_holes(m, "cam_plate", cam_plate_spots(m), cam_plate_seat(m), -1, "main_cap.hole_gap")


def cam_plate_bolt(m: Mechanism) -> b.Part:
    """A low round head, to fit behind the sprocket."""
    s = m.spec
    return rod_y(s["cam_plate.bolt_size"] / MM / 2, -s["cam_plate.bolt_length"] / MM, 0) + rod_y(s["cam_plate.bolt_head"] / 2, 0, s["cam_plate.bolt_tall"])


def damper_spots(m: Mechanism) -> list[tuple[float, float]]:
    s = m.spec
    return [(side * s["chain_damper.bolt_x"], (s["chain_damper.low"] + s["chain_damper.high"]) / 2) for side in SIDES]


def damper_seat(m: Mechanism) -> float:
    return timing.floor(m) + m.spec["chain_damper.bolt_seat"]


def damper(m: Mechanism) -> b.Part:
    """A bar between the chain's two runs, with a pad beside each."""
    s, face = m.spec, timing.floor(m)
    low, high, half = s["chain_damper.low"], s["chain_damper.high"], s["chain_damper.half_width"]
    thick, tall, pad = s["chain_damper.thickness"], s["chain_damper.pad_height"], s["chain_damper.pad"]
    shape = box(-half, half, low, high, thick, face + thick / 2)
    shape += [box(*sorted((side * (half - pad), side * half)), low, high, tall, face + tall / 2) for side in SIDES]
    seat = damper_seat(m)
    shape -= [rod_z(s["chain_damper.bolt_well"] / 2, 2, x, y, seat + 1) for x, y in damper_spots(m)]
    return shape - bolt_holes(m, "chain_damper", damper_spots(m), seat, -1, "main_cap.hole_gap")


# ------------------------------------------------------------------ front cover


def front_cover_spots(m: Mechanism) -> list[tuple[float, float]]:
    return both_sides(m, "front_cover", ("top", "upper", "lower", "foot"))


def front_cover_seat(m: Mechanism) -> float:
    return timing.front(m) + m.spec["front_cover.flange"]


def _front_outline(m: Mechanism, out: float, low: float):
    """Round over the cam sprocket, then straight down to the pan, this far outside the space inside."""
    s = m.spec
    wide = s["front_cover.foot"] + out
    return [(wide, low), Arc((0, cam_height(m)), s["front_cover.round"] + out, 0, 180), (-wide, low)]


def timing_pocket(m: Mechanism) -> b.Part:
    """What the block leaves for the timing set, open to the front and below. It matches the space inside the cover."""
    start = timing.floor(m)
    return prism(_front_outline(m, 0, rail(m) - 1), LONG, start + LONG / 2)


def _front_space(m: Mechanism, wall: float) -> b.Part:
    """The cover's body, or the space inside walls this thick. Deeper over the oil pump than over the cam."""
    s, face, low = m.spec, timing.front(m), rail(m)
    out = s["front_cover.wall"] - wall
    start, bottom = (face - 1, low - 1) if wall else (face, low)
    shape = b.Part()
    for deep, top in (("depth", s["front_cover.step"] - wall), ("cam_depth", LONG)):
        end = face + s[f"front_cover.{deep}"] - wall
        shape += prism(_front_outline(m, out, bottom), end - start, (start + end) / 2) & box(-LONG, LONG, -LONG, top, LONG)
    return shape


def front_cover(m: Mechanism) -> b.Part:
    s, face, low, seat = m.spec, timing.front(m), rail(m), front_cover_seat(m)
    end, wall, thick = face + s["front_cover.depth"], s["front_cover.wall"], s["front_cover.flange"]
    middle = (face + seat) / 2
    shape = _front_space(m, 0) + prism(_front_outline(m, s["front_cover.flange_width"], low), thick, middle)
    shape += [rod_z(s["front_cover.lug"] / 2, thick, x, y, middle) for x, y in front_cover_spots(m)]
    inside = _front_space(m, wall)
    shape -= inside
    # Along the bottom, a bar and two bosses for the oil pan's bolts.
    bar, wide = s["front_cover.bar"], s["front_cover.foot"]
    add = [box(-wide, wide, low, low + bar, s["front_cover.bar_width"], end - s["front_cover.bar_width"] / 2)]
    x, z = s["oil_pan.front_bolt"], block_rear(m) + (s["oil_pan.length"] + s["oil_pan.body_length"]) / 2
    add += [(b.Pos(side * x, 0, z) * rod_y(s["front_cover.pan_boss"] / 2, low, low + s["front_cover.pan_boss_height"])) & inside for side in SIDES]
    start, mouth, front = seal_place(m)[0], s["front_seal.outside"] / MM / 2, face + s["front_cover.seal_boss_depth"]
    add.append(tube(s["front_cover.seal_boss"] / 2, mouth, end - wall, front))
    cuts = [rod_z(mouth, front - start + 1, z=(start + front + 1) / 2), rod_z(s["balancer.hub"] / 2 + s["oil_pump.shaft_gap"], LONG)]
    return shape + add - cuts - pan_bolt_holes(m, "1") - bolt_holes(m, "front_cover", front_cover_spots(m), seat, -1, "main_cap.hole_gap")


def seal_place(m: Mechanism) -> tuple[float, float]:
    """The front seal's rear and front faces."""
    start = timing.front(m) + m.spec["front_seal.forward"]
    return start, start + m.spec["front_seal.width"] / MM


def _seal(outside: float, inside: float, start: float, end: float, lip: float) -> b.Part:
    """A ring open at one end, like a real seal's case, with a thin edge against the shaft."""
    middle = (outside + inside) / 2
    return tube(outside, inside, start, end) - tube(middle + lip, middle - lip, start + (end - start) / 3, end + 1)


def front_seal(m: Mechanism) -> b.Part:
    s = m.spec
    start, end = seal_place(m)
    return _seal(s["front_seal.outside"] / MM / 2, s["balancer.hub"] / 2 + s["front_seal.film"], start, end, s["front_seal.lip"])


# ------------------------------------------------------------------- rear cover


def rear_cover_spots(m: Mechanism) -> list[tuple[float, float]]:
    return both_sides(m, "rear_cover", ("top", "upper", "lower", "foot"))


def rear_cover_faces(m: Mechanism) -> tuple[float, float]:
    """Against the block, and the side facing the flywheel."""
    s = m.spec
    back = block_rear(m) + s["rear_cover.inset"]
    return back + s["rear_cover.thickness"], back


def rear_cover_outline(m: Mechanism, out: float = 0) -> b.Sketch:
    s, low = m.spec, rail(m)
    half = [(s["rear_cover.wide"], low - out), *((s[f"rear_cover.edge_{k}_x"], s[f"rear_cover.edge_{k}_y"]) for k in ("low", "middle", "high", "top"))]
    flat = b.make_face(b.Polyline(*half, *[(-x, y) for x, y in half[::-1]], close=True))
    return b.offset(flat, out) if out else flat


def rear_cover_recess(m: Mechanism) -> b.Part:
    """The space the block leaves for the cover, open to the rear and below."""
    face, gap = rear_cover_faces(m)[0], m.spec["rear_cover.gap"]
    return b.Pos(0, 0, face) * b.extrude(rear_cover_outline(m, gap), 2, dir=(0, 0, -1))


def rear_cover(m: Mechanism) -> b.Part:
    s, (face, back) = m.spec, rear_cover_faces(m)
    shape = b.Pos(0, 0, face) * b.extrude(rear_cover_outline(m), face - back, dir=(0, 0, -1))
    shape -= rod_z(s["rear_seal.outside"] / MM / 2, LONG)
    return shape - pan_bolt_holes(m, str(len(block.mains(m)))) - bolt_holes(m, "rear_cover", rear_cover_spots(m), back, 1, "main_cap.hole_gap")


def rear_seal(m: Mechanism) -> b.Part:
    s, (_, back) = m.spec, rear_cover_faces(m)
    start = back + s["rear_seal.inset"]
    ring = _seal(s["rear_seal.outside"] / MM / 2, s["crank.flange"] / MM / 2 + s["front_seal.film"], 0, s["rear_seal.width"], s["rear_seal.lip"])
    return b.Pos(0, 0, start) * ring


# ----------------------------------------------------------- valley and lifters


def valley_spots(m: Mechanism) -> list[tuple[float, float]]:
    """Beside each main bearing, where they miss the small head bolts of both banks."""
    return [(side * m.spec["valley_cover.bolt_x"], z) for z in block.mains(m) for side in SIDES]


def valley_space(m: Mechanism) -> b.Part:
    """The hollow the cover closes, between the two rows of lifters."""
    s, spots = m.spec, block.mains(m)
    low, high, top = s["valley_cover.space_floor"], s["valley_cover.space_top"], s["block.valley"]
    half = [(low, s["valley_cover.space_bottom"]), (high, top), (high, top + 1)]
    front, rear = spots[0] - s["valley_cover.space_end"], spots[-1] + s["valley_cover.space_end"]
    return prism(half + [(-x, y) for x, y in half[::-1]], front - rear, (front + rear) / 2)


def valley_cover(m: Mechanism) -> b.Part:
    s, spots, y = m.spec, block.mains(m), m.spec["block.valley"]
    thick, half, past = s["valley_cover.thickness"], s["valley_cover.half_width"], s["valley_cover.past_bolts"]
    long, middle = spots[0] - spots[-1] + 2 * past, (spots[0] + spots[-1]) / 2
    shape = rounded(-half, half, long, middle, past, y, y + thick)
    raised = s["valley_cover.panel"]
    shape += rounded(-raised, raised, long - 2 * past, middle, past, y, y + thick + s["valley_cover.panel_height"])
    r = s["valley_cover.bolt_size"] / MM / 2 + s["main_cap.hole_gap"]
    return shape - [b.Pos(x, 0, z) * rod_y(r, y - 1, y + 1) for x, z in valley_spots(m)]


def valley_bolt_holes(m: Mechanism) -> list[b.Part]:
    s, top = m.spec, m.spec["block.valley"]
    deep = s["valley_cover.bolt_length"] / MM - s["valley_cover.thickness"] + s["block.hole_end"]
    return [b.Pos(x, 0, z) * rod_y(s["valley_cover.bolt_size"] / MM / 2 + s["head.thread_gap"], top - deep, top + 1) for x, z in valley_spots(m)]


def lifter_tray(m: Mechanism) -> b.Part:
    """Holds the lifters of two cylinders square to the cam by the flats on their sides."""
    s, x, low = m.spec, float(m.cam_center[0]), m.spec["block.lifter_top"]
    pair, gap = rows(m)[:2], s["lifter_tray.gap"]
    end = s["block.pocket_end"] - gap
    long, middle, half = pair[0] - pair[1] + 2 * end, sum(pair) / 2, s["block.lifter_pocket"] / 2 - gap
    guide, top = low + s["lifter_tray.guide"], low + s["lifter_tray.height"]
    shape = box(x - half, x + half, low, top, long, middle)
    round_, flat = s["lifter.body"] / 2 + s["lifter_tray.body_gap"], s["lifter.flat"] / 2 + s["lifter_tray.flat_gap"]
    for z in pair:
        for v in VALVES:
            spot = z + m.lifter_z[v] - m.bore_z
            shape -= b.Pos(x, 0, spot) * rod_y(round_, low - 1, guide)
            shape -= box(x - flat, x + flat, low, top + 1, 2 * round_, spot)
    seat = tray_bolt_seat(m)
    hole = s["lifter_tray.bolt_size"] / MM / 2 + s["main_cap.hole_gap"]
    return shape - b.Pos(x, 0, middle) * (rod_y(hole, low - 1, seat) + rod_y(s["lifter_tray.bolt_well"] / 2, seat, top + 1))


def tray_bolt_seat(m: Mechanism) -> float:
    return m.spec["block.lifter_top"] + m.spec["lifter_tray.bolt_seat"]


def tray_bolt_spots(m: Mechanism) -> list[tuple[float, float, float]]:
    """Under each bolt's head: between the two cylinders its tray serves."""
    return [(float(m.cam_center[0]), tray_bolt_seat(m), (one + two) / 2) for one, two in zip(rows(m)[::2], rows(m)[1::2])]


def tray_bolt_holes(m: Mechanism) -> list[b.Part]:
    s = m.spec
    long = s["lifter_tray.bolt_length"] / MM + s["block.hole_end"]
    return [b.Pos(x, y, z) * rod_y(s["lifter_tray.bolt_size"] / MM / 2 + s["head.thread_gap"], -long, 0) for x, y, z in tray_bolt_spots(m)]


# ----------------------------------------------------------------- valve covers


def _cover_body(m: Mechanism, inset: float, low: float, high: float) -> b.Part:
    s, spots = m.spec, between(m)
    front, rear = spots[0] + s["head.end_wall"] - inset, spots[-1] - s["head.end_wall"] + inset
    shape = rounded(inset - s["head.intake_face"], s["head.cover_outboard"] - inset, front - rear, (front + rear) / 2, s["head.cover_corner"] - inset / 2, low, high)
    return b.fillet(shape.edges().group_by(b.Axis.Y)[-1], s["valve_cover.edge"]) if inset else shape


def valve_cover(m: Mechanism) -> b.Part:
    s, face, top = m.spec, cover_face(m), valve_cover_top(m)
    wall, step = s["valve_cover.wall"], s["valve_cover.flange_step"]
    shape = _cover_body(m, 0, face, face + s["valve_cover.flange"]) + _cover_body(m, step, face, top)
    shape -= _cover_body(m, step + wall, face - 1, top - wall)
    add, cuts = [], []
    low, well = cover_face(m) + s["valve_cover.post_above"] + s["valve_cover.post_gap"], s["valve_cover.bolt_well"] / 2
    for x, seat, z in valve_cover_spots(m):
        spot = b.Pos(x, 0, z)
        add += [spot * rod_y(s["valve_cover.post"] / 2, low, top - wall), spot * rod_y(well + wall, seat - wall, top - wall)]
        cuts += [spot * rod_y(well, seat, top + 1), spot * rod_y(s["valve_cover.bolt_size"] / MM / 2 + s["main_cap.hole_gap"], low - 1, top)]
    long = s["coil_bracket.bolt_length"] / MM + s["block.hole_end"]
    for x, y, z in bracket_spots(m):
        add.append(b.Pos(x, y, z) * rod_y(s["valve_cover.post"] / 2, -long - wall, -s["coil_bracket.thickness"] - wall / 2))
        cuts.append(b.Pos(x, y, z) * rod_y(s["coil_bracket.bolt_size"] / MM / 2 + s["head.thread_gap"], -long, 1))
    return shape + add - cuts


def oil_filler(m: Mechanism) -> b.Part:
    """From the valve cover to the hole in the red cover. Engine frame, drawn as if on the driver side, though it is on the other."""
    s, panel = m.spec, Panel(m)
    x, z, r = s["cover.hole_x"], panel.rear + s["cover.hole_in"], s["oil_filler.tube"] / 2
    start = m.to_engine([[-s["oil_filler.start_x"], valve_cover_top(m) - s["oil_filler.below_top"]]], z)[0]
    turn, top = s["oil_filler.turn"], s["oil_filler.top"]
    path = b.FilletPolyline(tuple(map(float, start)), (x, turn, z), (x, top, z), radius=s["oil_filler.bend"])
    way = path % 0
    neck = b.sweep(b.Plane(origin=tuple(map(float, start)), z_dir=tuple(way)) * b.Circle(r), path=path)
    neck -= block.on_bank(m, 1, _cover_body(m, s["valve_cover.flange_step"], cover_face(m) - 2, valve_cover_top(m)))
    cap = s["oil_filler.cap"] / 2
    return neck + b.Pos(x, 0, z) * (rod_y(cap, top - s["oil_filler.cap_height"], top) + (box(-cap, cap, top, top + s["oil_filler.grip"], s["oil_filler.grip"]) & rod_y(cap, top, top + 1)))


# --------------------------------------------------------------------- ignition


def bracket_spots(m: Mechanism) -> list[tuple[float, float, float]]:
    """Under the head of each bolt that holds a coil bracket on: between the coils, and at each end."""
    s = m.spec
    return [(-s["coil_bracket.bolt_x"], valve_cover_top(m) + s["coil_bracket.thickness"], z) for z in between(m)]


def coil_bracket(m: Mechanism) -> b.Part:
    s, y, spots = m.spec, valve_cover_top(m), between(m)
    half, end = s["coil_bracket.width"] / 2, s["coil_bracket.past_bolts"]
    middle = -s["coil_bracket.bolt_x"]
    shape = rounded(middle - half, middle + half, spots[0] - spots[-1] + 2 * end, (spots[0] + spots[-1]) / 2, end, y, y + s["coil_bracket.thickness"])
    return shape - [b.Pos(x, 0, z) * rod_y(s["coil_bracket.bolt_size"] / MM / 2 + s["main_cap.hole_gap"], y - 1, y + 1) for x, _, z in bracket_spots(m)]


def coil(m: Mechanism) -> b.Part:
    """Lies on its bracket. Origin at the middle of its base, its tower pointing outboard, +X. Its two bolts are drawn with it."""
    s = m.spec
    wide, long, tall, foot = s["coil.width"] / 2, s["coil.length"], s["coil.height"], s["coil.foot"]
    apart = s["coil.bolt_spacing"] / MM / 2
    shape = b.Pos(0, 0, -apart) * b.extrude(b.Plane.XY * b.Pos(0, foot / 2) * b.Rectangle(s["coil.foot_width"], foot), 2 * apart, dir=(0, 0, 1))
    body = box(-wide, wide, 0, tall, long)
    shape += b.fillet(body.edges().filter_by(b.Axis.Z), s["coil.corner"])
    head = rod_y(s["fastener.m6_flange"] / 2, foot, foot + s["fastener.m6_thick"]) + hex_y(s["fastener.m6_hex"], foot, foot + s["fastener.m6_tall"])
    shape += [b.Pos(0, 0, z) * x for z in (-apart, apart) for x in (rod_y(s["coil.foot_width"] / 2, 0, foot), head)]
    shape += b.Pos(0, s["coil.tower_height"], 0) * b.Rot(0, 0, -90) * rod_y(s["coil.tower"] / 2, 0, wide + s["coil.tower_length"])
    plug = s["coil.connector"] / 2  # where the harness plugs in
    return shape + box(-wide - 2 * plug, 0, tall - 3 * plug, tall - plug, 4 * plug)


def plug(m: Mechanism) -> b.Part:
    """Origin at its seat, pointing out of the head along +Y."""
    s = m.spec
    p = lambda name: s[f"plug.{name}"]  # noqa: E731
    r, reach, end = s["head.plug_thread"] / 2 - s["head.thread_gap"], s["head.plug_reach"], s["head.plug_reach"] + p("electrode_past")
    shape = rod_y(r, -reach, 0) + rod_y(p("seat") / 2, 0, p("seat_height")) + hex_y(p("hex") * 2 / math.sqrt(3), p("seat_height"), p("hex_height"))
    shape += turned([(0, 0), (p("insulator") / 2, 0), (p("insulator") / 2, p("insulator_end")), (p("terminal") / 2, p("insulator_end") + p("terminal") / 2), (p("terminal") / 2, p("height")), (0, p("height"))])
    shape += rod_y(p("electrode") / 2, -end, 0)
    strap, low = p("strap"), end + p("gap")
    edge = r - strap  # inside the threads
    return shape + box(edge - strap, edge, -low - strap, strap - reach, 2 * strap) + box(-p("electrode") / 2, edge, -low - strap, -low, 2 * strap)


def spark(m: Mechanism) -> np.ndarray:
    """The middle of a plug's gap, in the plug's own frame."""
    s = m.spec
    return np.array([0, -s["head.plug_reach"] - s["plug.electrode_past"] - s["plug.gap"] / 2, 0])


def wire(m: Mechanism) -> b.Part:
    """From a coil's tower round to its plug, with a boot over each. Its own +Y is halfway between the ways the two boots pull off."""
    s = m.spec
    seat, away = m.plug_seat, m.plug_way
    tip = m.coil_seat + [s["coil.width"] / 2 + s["coil.tower_length"], s["coil.tower_height"]]
    r, wide = s["wire.size"] / MM / 2, s["wire.boot"] / 2

    def boot(at, way, start: float, end: float, bore: float) -> b.Part:
        """Around a post that ends at `at`, reaching `start` back over it and `end` past it."""
        plane = b.Plane(origin=(*map(float, at), 0), x_dir=(0, 0, 1), z_dir=(*map(float, way), 0))
        body = b.Pos(0, 0, (end - start) / 2) * b.Cylinder(wide, start + end) + b.Pos(0, 0, end) * b.Cone(wide, r, wide, align=(b.Align.CENTER, b.Align.CENTER, b.Align.MIN))
        return plane * (body - b.Pos(0, 0, -start) * b.Cylinder(bore, 2 * start))

    top = seat + s["plug.height"] * away
    begin, stop = tip + [s["wire.boot_past"], 0], top + s["wire.boot_past"] * away
    middle = seat + [s["wire.out"], s["wire.up"]]
    path = b.Spline(*[(*map(float, p), 0) for p in (begin, middle, stop)], tangents=[(1, 0, 0), (*map(float, -away), 0)])
    shape = b.sweep(b.Plane(origin=(*map(float, begin), 0), z_dir=(1, 0, 0)) * b.Circle(r), path=path)
    shape += boot(tip, (1, 0), s["wire.coil_boot"], s["wire.boot_past"], s["coil.tower"] / 2 + s["wire.boot_gap"])
    shape += boot(top, away, s["wire.plug_boot"], s["wire.boot_past"], s["plug.insulator"] / 2 + s["wire.boot_gap"])
    return b.Rot(0, 0, 90 - m.wire_pull) * b.Pos(*map(float, -seat), 0) * shape


# --------------------------------------------------------------- throttle body


def throttle_body(m: Mechanism) -> b.Part:
    s, y, back = m.spec, m.spec["intake.throttle_y"], m.spec["intake.neck_front"]
    front, bore = back + s["throttle.length"], s["throttle.bore"] / MM / 2
    outside = bore + s["throttle.wall"]
    shape = throttle_flange(m, back, throttle_seat(m)) + rod_z(outside, front - back, 0, y, (front + back) / 2)
    lip = s["throttle.lip"]
    shape += rod_z(outside + lip, lip, 0, y, front - lip / 2)
    # The motor and its gears on one side, the position sensor on the other.
    z, half = back + s["throttle.shaft_forward"], s["throttle.housing"] / 2
    shape += box(-outside - s["throttle.sensor"], 0, y - half, y + half, 2 * half, z)
    shape += box(0, outside + s["throttle.motor"], y - half - s["throttle.motor_drop"], y + half, 2 * half, z)
    shape += b.Pos(outside + s["throttle.motor"] / 2, y - s["throttle.motor_drop"], z) * rod_z(half, 3 * half)
    shape -= rod_z(bore, LONG, 0, y)
    return shape - bolt_holes(m, "throttle", throttle_spots(m), throttle_seat(m), -1, "main_cap.hole_gap")


def throttle_blade(m: Mechanism) -> b.Part:
    """The plate that opens and closes, on its shaft, nearly shut."""
    s, y = m.spec, m.spec["intake.throttle_y"]
    bore, gap = s["throttle.bore"] / MM / 2, s["throttle.blade_gap"]
    disc = b.Rot(s["throttle.blade_angle"], 0, 0) * rod_z(bore, s["throttle.blade"]) & rod_z(bore - gap, 2)
    shaft = b.Rot(0, 90, 0) * rod_z(s["throttle.shaft"] / 2, 2 * (bore - gap))
    return b.Pos(0, y, s["intake.neck_front"] + s["throttle.shaft_forward"]) * (disc + (shaft & rod_z(bore - gap, 2)))


def block_cuts(m: Mechanism) -> list[b.Part]:
    """What everything here needs in the block: bolt holes, the hollow under the valley cover, the timing set's pocket and the rear cover's recess."""
    out = [valley_space(m), timing_pocket(m), rear_cover_recess(m), *valley_bolt_holes(m)]
    for group, spots, seat, way in (
        ("cam_plate", cam_plate_spots(m), cam_plate_seat(m), -1), ("chain_damper", damper_spots(m), damper_seat(m), -1),
        ("front_cover", front_cover_spots(m), front_cover_seat(m), -1), ("rear_cover", rear_cover_spots(m), rear_cover_faces(m)[1], 1),
    ):
        out += bolt_holes(m, group, spots, seat, way)
    return out + [block.on_bank(m, side, hole) for side in SIDES for hole in tray_bolt_holes(m)]


BOLTS = ("chain_damper", "front_cover", "rear_cover", "valley_cover", "lifter_tray", "valve_cover", "coil_bracket", "throttle")
MAKERS = {
    "cam_plate": cam_plate, "cam_plate_bolt": cam_plate_bolt, "chain_damper": damper,
    "front_cover": front_cover, "front_seal": front_seal, "rear_cover": rear_cover, "rear_seal": rear_seal,
    "valley_cover": valley_cover, "lifter_tray": lifter_tray, "valve_cover": valve_cover, "oil_filler": oil_filler,
    "coil_bracket": coil_bracket, "coil": coil, "plug": plug, "wire": wire,
    "throttle_body": throttle_body, "throttle_blade": throttle_blade,
} | {f"{group}_bolt": partial(small_bolt, group=group) for group in BOLTS}
