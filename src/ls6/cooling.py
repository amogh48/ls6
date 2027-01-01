"""The water pump: housing, impeller, pulley, thermostat housing and gaskets.

Shapes are in the pump's own frame: z = 0 on the front face of the block, and the pump's shaft along
z. The housing is the walls around its passages, so the paths coolant takes through it are real holes.
Cool water comes in low on the passenger side and runs to the middle of the impeller. That throws it
out to a lower port on each side. Hot water comes back through the two upper ports, which meet at the
outlet. Inside the block the ports are only shallow recesses.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b

from . import timing
from .ends import bolt_holes, small_bolt
from .glb import MM
from .kinematics import Mechanism
from .oiling import joined, sheet
from .solids import Arc, box, hex_y, prism, rod_y, rod_z, turned

LONG = 40  # further than any cut needs to reach
SIDES = (1, -1)  # driver, passenger


def place(m: Mechanism) -> tuple[float, float, float]:
    """The pump's own frame in the engine's."""
    return 0.0, m.spec["water_pump.height"], timing.front(m)


def bolt_spots(m: Mechanism) -> list[tuple[float, float]]:
    s = m.spec
    return [(side * s[f"water_pump.{k}_x"], s[f"water_pump.{k}_y"]) for side in SIDES for k in ("top", "outer", "low")]


def thermostat_spots(m: Mechanism) -> list[tuple[float, float]]:
    s, a = m.spec, math.radians(m.spec["thermostat.bolt_angle"])
    x, y, r = -s["water_pump.inlet_x"], s["water_pump.inlet_y"], s["thermostat.bolt_spacing"] / 2
    return [(x - way * r * math.cos(a), y + way * r * math.sin(a)) for way in SIDES]


def thermostat_seat(m: Mechanism) -> float:
    return m.spec["water_pump.inlet_face"] + m.spec["thermostat.flange"]


def _hull(rounds, start: float, end: float) -> b.Part:
    """Straight sides around circles, each (x, y, radius)."""
    edges = [b.Pos(x, y) * b.Edge.make_circle(r) for x, y, r in rounds]
    return b.Pos(0, 0, start) * b.extrude(b.make_hull(edges), end - start, dir=(0, 0, 1))


def _pipe(points, radius: float, bend: float, past: float = 0) -> b.Part:
    """A round bar along straight runs with a bend at each corner, carried on `past` its last point."""
    points = [b.Vector(*p) for p in points]
    points[-1] += (points[-1] - points[-2]).normalized() * past
    return b.sweep(b.Plane(origin=points[0], z_dir=points[1] - points[0]) * b.Circle(radius), path=b.FilletPolyline(*points, radius=bend))


def _rod_x(radius: float, x0: float, x1: float, y: float, z: float) -> b.Part:
    return b.Pos((x0 + x1) / 2, y, z) * b.Rot(0, 90, 0) * b.Cylinder(radius, abs(x1 - x0))


# ------------------------------------------------------------- where it meets the block


def _pad(m: Mechanism, side: int) -> list[tuple[float, float, float]]:
    return [(x, y, m.spec["water_pump.pad"]) for x, y in bolt_spots(m) if x * side > 0]


def _ports(m: Mechanism, side: int, start: float, end: float) -> list[b.Part]:
    """One side's two openings: round above, where hot water comes out of the block, and square below, where cool water goes in."""
    s = m.spec
    half, x, y = s["water_pump.port_low"] / 2, side * s["water_pump.port_low_x"], s["water_pump.port_low_y"]
    return [rod_z(s["water_pump.port_high"] / 2, end - start, side * s["water_pump.port_high_x"], s["water_pump.port_high_y"], (start + end) / 2),
            box(x - half, x + half, y - half, y + half, end - start, (start + end) / 2)]


def block_cuts(m: Mechanism) -> list[b.Part]:
    """In the block, in the engine frame: both sides' ports and six threaded holes."""
    deep, s = m.spec["water_pump.port_depth"], m.spec
    cuts = [x for side in SIDES for x in _ports(m, side, -deep, 1)] + bolt_holes(m, "water_pump", bolt_spots(m), s["water_pump.bolt_seat"], -1)
    return [b.Pos(*place(m)) * x for x in cuts]


def gasket(m: Mechanism) -> b.Part:
    """The driver side one, lying on its own middle, so the other is the same one turned round."""
    s, thick = m.spec, m.spec["water_pump.gasket"]
    shape = _hull(_pad(m, 1), -thick / 2, thick / 2)
    hole = s["water_pump.bolt_size"] / MM / 2 + s["main_cap.hole_gap"]
    return shape - _ports(m, 1, -1, 1) - [rod_z(hole, 2, x, y) for x, y, _ in _pad(m, 1)]


# -------------------------------------------------------------------------- housing


def _passages(m: Mechanism, wall: float) -> list[b.Part]:
    """What the coolant runs through, or the same thing with this much metal around it."""
    s = m.spec
    p = lambda name: s[f"water_pump.{name}"]  # noqa: E731
    z, r, bend, start = p("pipe_z"), p("pipe") / 2 + wall, p("pipe_bend"), p("gasket") if wall else 0
    low_y, high_y, tower = p("port_low_y"), p("port_high_y"), (-p("tower_x"), p("over_y"), z)
    out = []
    for side in SIDES:
        low, high = side * p("port_low_x"), side * p("port_high_x")
        out.append(_pipe([(side * p("chamber") / 2 - side * r, low_y, z), (low, low_y, z), (low, low_y, start)], r, bend))
        over = [(p("near_x"), p("near_y"), z), (p("over_x"), p("over_y"), z)] if side > 0 else [(-p("around_x"), p("around_y"), z)]
        out.append(_pipe([(high, high_y, start), (high, high_y, z), *over, tower], r, bend, wall))
    x, y, deep, mid = -p("inlet_x"), p("inlet_y"), p("inlet_z"), p("eye_z")
    path = [(x, y, p("inlet_face")), (x, y, deep), (-p("inlet_level"), y, deep), (-p("inlet_rise"), y, mid), (0, 0, mid)]
    out.append(_pipe(path, p("inlet_pipe") / 2 + wall, p("inlet_bend")))
    # Around the impeller, and the space in front of it that feeds its middle.
    back, front, eye = p("back") + p("cover"), p("chamber_front") + wall, p("eye") / 2 + wall
    out.append(rod_z(p("chamber") / 2 + wall, front - back, z=(front + back) / 2))
    top = mid + p("inlet_pipe") / 2 + wall
    out.append(rod_z(eye, top - back, z=(top + back) / 2))
    # Where the two return passages meet, and the tube for the upper hose.
    bottom, roof = p("tower_low") - wall, p("tower_top") - (0 if wall else p("wall"))
    out.append(b.Pos(-p("tower_x"), 0, p("tower_z")) * rod_y(p("tower") / 2 - p("wall") + wall, bottom, roof))
    hose = p("outlet_hose") / 2 - (0 if wall else p("tube_wall"))
    begin, end = p("tower_z") - wall, p("outlet_front") + (0 if wall else 1)
    return [*out, rod_z(hose, end - begin, -p("outlet_x"), p("outlet_y"), (end + begin) / 2)]


def housing(m: Mechanism) -> b.Part:
    s = m.spec
    p = lambda name: s[f"water_pump.{name}"]  # noqa: E731
    wall, start, seat = p("wall"), p("gasket"), p("bolt_seat")
    drum, x, y = (0, 0, p("chamber") / 2 + wall), -p("inlet_x"), p("inlet_y")
    # Flat webs tie everything together, as in the casting.
    web = (p("web_back"), p("web_back") + p("web"))
    add = [_hull([drum, *_pad(m, 1)], *web), _hull([drum, *_pad(m, -1)], *web)]
    add.append(_hull([drum, (-p("tower_x"), p("over_y"), p("web_round")), (x, y, p("inlet_pipe") / 2 + wall)], *web))
    add += [_hull(_pad(m, side), start, web[1]) for side in SIDES]
    add += [rod_z(p("boss") / 2, seat - start, *spot, (seat + start) / 2) for spot in bolt_spots(m)]
    add += _passages(m, wall)
    snout, deep = p("snout_front"), p("eye_z")
    add.append(rod_z(p("snout") / 2, snout - deep, z=(snout + deep) / 2))
    # The face the thermostat housing bolts to.
    face, lug = p("inlet_face"), s["thermostat.lug"]
    add.append(_hull([(x, y, p("inlet_pipe") / 2 + 2 * wall), *[(*spot, lug) for spot in thermostat_spots(m)]], face - s["thermostat.flange"], face))
    long = s["thermostat.bolt_length"] / MM
    add += [rod_z(lug, long, *spot, face - long / 2) for spot in thermostat_spots(m)]
    # Ears that hold the belt's idler and tensioner.
    ear, front = p("ear"), p("ear_front")
    ears = [((-p("idler_x"), p("idler_y")), (-p("tower_x"), p("around_y"))), ((-p("tensioner_x"), p("tensioner_y")), (-p("around_x"), 0))]
    add += [joined(spot, ear, root, ear, p("web_back"), web[1]) for spot, root in ears]
    add += [rod_z(ear, front - p("web_back"), *spot, (front + p("web_back")) / 2) for spot, _ in ears]
    heaters, end = [(p(f"heater_{k}") / 2, p(f"heater_{k}_y")) for k in ("high", "low")], -p("heater_end")
    add += [_rod_x(r, x, end, at, p("heater_z")) for r, at in heaters]
    cuts = [*_passages(m, 0), *[_x for side in SIDES for _x in _ports(m, side, -1, p("port_reach"))], rod_z(p("shaft") / 2 + p("shaft_gap"), LONG)]
    cuts += bolt_holes(m, "water_pump", bolt_spots(m), seat, -1, "main_cap.hole_gap")
    cuts += bolt_holes(m, "thermostat", thermostat_spots(m), thermostat_seat(m), -1)
    cuts += [rod_z(p("ear_hole") / 2, LONG, *spot) for spot, _ in ears]
    cuts += [_rod_x(r - p("tube_wall"), end + p("heater_deep"), end - 1, at, p("heater_z")) for r, at in heaters]
    shape = b.Part() + add
    return shape - cuts - rod_z(drum[2], 2, z=p("back") + p("cover") - 1)  # where the back plate goes


def back_plate(m: Mechanism) -> b.Part:
    """Closes the chamber the impeller turns in."""
    s, thick = m.spec, m.spec["water_pump.cover"]
    return rod_z(s["water_pump.chamber"] / 2 + s["water_pump.wall"], thick, z=s["water_pump.back"] + thick / 2)


# --------------------------------------------------------------------- what turns


def impeller(m: Mechanism) -> b.Part:
    """A disc with vanes on its front, and the shaft that carries it out to the pulley. Each vane trails as it goes outward."""
    s = m.spec
    p = lambda name: s[f"water_pump.{name}"]  # noqa: E731
    back, tip, root, count = p("impeller_back"), p("impeller") / 2, p("vane_root"), round(p("vanes"))
    front = back + p("impeller_depth")
    shape = rod_z(tip, p("disc"), z=back + p("disc") / 2) + rod_z(p("hub") / 2, front - back, z=(front + back) / 2)
    shape += rod_z(p("shaft") / 2, p("nose") - back, z=(p("nose") + back) / 2)
    steps = 6
    for k in range(count):
        line = []
        for i in range(steps + 1):  # it turns counterclockwise, so the tip is clockwise of the root
            part = i / steps
            r, a = root + part * (tip - root), math.radians(360 * k / count - p("vane_sweep") * part * part)
            line.append((r * math.cos(a), r * math.sin(a)))
        shape += prism(sheet(line, p("vane")), front - back, (front + back) / 2)
    return shape & rod_z(tip, LONG)


def pulley(m: Mechanism) -> b.Part:
    """A cup, open to the rear. The smooth back of the belt runs on it, so it has no grooves."""
    s = m.spec
    p = lambda name: s[f"water_pump.{name}"]  # noqa: E731
    r, wall, back, face, bore = p("pulley") / 2, p("pulley_wall"), p("pulley_back"), p("pulley_face"), p("shaft") / 2
    belt, (x, y), flat = back + p("pulley_width"), (p("dome_out"), p("dome_forward")), p("pulley_flat")
    # A round shoulder from the belt's edge runs smoothly into the sloping face.
    tilt = math.atan2(x - flat, face - y)
    along, up = math.cos(tilt), math.sin(tilt)
    shoulder = -math.dist((r, belt), (x, y)) ** 2 / 2 / ((r - x) * along + (belt - y) * up)
    u, v = x - shoulder * along, y - shoulder * up
    small = shoulder - wall
    outer = Arc((u, v), shoulder, math.degrees(math.atan2(belt - v, r - u)), math.degrees(tilt))
    inner = Arc((u, v), small, math.degrees(tilt), math.degrees(math.acos((r - wall - u) / small)))
    slope = (face - y) / (x - flat)
    under = u + small * along - (face - wall - v - small * up) / slope  # where the inside levels out
    cup = turned([(r, back), outer, (flat, face), (bore, face), (bore, face - wall), (under, face - wall), inner, (r - wall, back)])
    return b.Rot(90, 0, 0) * (cup + hex_y(p("hex"), face - wall, p("hex_front"))) - rod_z(bore, LONG)


# -------------------------------------------------------------- thermostat housing


def thermostat_housing(m: Mechanism) -> b.Part:
    """An elbow for the lower hose. The thermostat inside it isn't drawn."""
    s = m.spec
    x, y, face, seat = -s["water_pump.inlet_x"], s["water_pump.inlet_y"], s["water_pump.inlet_face"], thermostat_seat(m)
    r, z, end, bead = s["thermostat.hose"] / 2, s["thermostat.tube_z"], -s["thermostat.tube_end"], s["thermostat.bead"]
    shape = _hull([(x, y, r + s["water_pump.wall"]), *[(*spot, s["thermostat.lug"]) for spot in thermostat_spots(m)]], face, seat)
    path = lambda start, stop: [(x, y, start), (x, y, z), (stop, y, z)]  # noqa: E731
    shape += _pipe(path(face, end), r, s["thermostat.bend"])
    shape += _rod_x(r + bead, end + bead, end + 3 * bead, y, z)
    shape -= _pipe(path(face - 1, end - 1), r - s["water_pump.tube_wall"], s["thermostat.bend"])
    return shape - bolt_holes(m, "thermostat", thermostat_spots(m), seat, -1, "main_cap.hole_gap")


MAKERS = {
    "water_housing": housing, "water_back": back_plate, "water_impeller": impeller, "water_pulley": pulley, "water_gasket": gasket,
    "water_bolt": partial(small_bolt, group="water_pump"),
    "thermostat_housing": thermostat_housing, "thermostat_bolt": partial(small_bolt, group="thermostat"),
}
