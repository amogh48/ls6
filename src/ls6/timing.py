"""The timing chain: how it runs, and the shapes of its links and sprockets.

The chain is a closed loop, measured in links. It runs clockwise seen from the front: over the cam
sprocket, down the driver side, under the crank sprocket and back up. On a sprocket each link takes
up one tooth, so the pins stay in the teeth exactly. Between the sprockets the pins are one pitch
apart on a straight line. Every pin follows the same path, one link behind the pin ahead of it.

Shapes are in the engine frame along the crank, z = 0 at the first throw. The crank sprocket turns
about the crank axis and the cam sprocket about the cam axis, both with a tooth gap where the chain
needs one at crank angle 0.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b
import numpy as np

from .glb import MM
from .kinematics import Mechanism, Pose, turn_z
from .solids import Arc, box, hex_y, prism, rod_y, rod_z
from .spec import SpecError


class Drive:
    def __init__(self, m: Mechanism):
        s = m.spec
        self.pitch, self.links = s["chain.pitch"], round(s["chain.links"])
        self.teeth = {"crank": round(s["chain.crank_teeth"]), "cam": round(s["chain.cam_teeth"])}
        if self.teeth["cam"] != 2 * self.teeth["crank"]:
            raise SpecError("the cam sprocket must have twice the crank sprocket's teeth")
        if self.links % 2 or self.teeth["cam"] % 2:
            raise SpecError("inner and outer links only take turns when the counts are even")
        self.radius = {k: self.pitch / 2 / math.sin(math.pi / n) for k, n in self.teeth.items()}
        apart = s["cam.cam_to_crank"]
        self.center = {"crank": np.zeros(2), "cam": np.array([0.0, apart])}
        self.lean = math.asin((self.radius["cam"] - self.radius["crank"]) / apart)  # of each straight run
        self.step = {k: 2 * math.pi / n for k, n in self.teeth.items()}
        over, under = (math.pi + 2 * self.lean) / self.step["cam"], (math.pi - 2 * self.lean) / self.step["crank"]
        run = apart * math.cos(self.lean) / self.pitch
        if abs(over + under + 2 * run - self.links) * self.pitch > s["chain.pin_gap"]:
            raise SpecError(f"{self.links} links at this pitch don't close: the loop is {over + under + 2 * run:.3f} links long")
        run = (self.links - over - under) / 2
        # Where each stretch starts: over the cam, down, under the crank, up.
        self.starts = np.array([0.0, over, over + run, over + run + under, self.links])
        # Pin 0 is placed so the crank sprocket has a tooth gap in line with the first throw, which is up its own frame.
        up = math.pi / 2 - math.radians(m.bank)
        self.first = (self.starts[2] + (-self.lean - up) / self.step["crank"]) % 1
        # The cam sprocket's teeth, turned from a gap at the top of its own frame to where the pins are.
        self.cam_phase = (math.pi + self.lean - self.first * self.step["cam"] - up) % self.step["cam"]

    def pin(self, along) -> np.ndarray:
        """Where a pin is, seen from the front, this many links along the loop."""
        q = np.asarray(along, dtype=float) % self.links
        out = np.empty((*q.shape, 2))
        _, right, bottom, left, _ = self.starts
        corners = {way: np.array([way * math.cos(self.lean), -math.sin(self.lean)]) for way in (1, -1)}
        touch = {(k, way): self.center[k] + self.radius[k] * corners[way] for k in self.center for way in (1, -1)}
        for k, where, turned in (
            ("cam", q < right, math.pi + self.lean - q * self.step["cam"]),
            ("crank", (q >= bottom) & (q < left), -self.lean - (q - bottom) * self.step["crank"]),
        ):
            out[where] = (self.center[k] + self.radius[k] * np.stack([np.cos(turned), np.sin(turned)], axis=-1))[where]
        for where, start, end, a, c in (
            ((q >= right) & (q < bottom), right, bottom, touch["cam", 1], touch["crank", 1]),
            (q >= left, left, self.links, touch["crank", -1], touch["cam", -1]),
        ):
            out[where] = (a + ((q - start) / (end - start))[..., None] * (c - a))[where]
        return out

    def link(self, along, z: float) -> Pose:
        """A link whose trailing pin is this far along the loop. It points up +Y at the next pin."""
        here, there = self.pin(along), self.pin(np.asarray(along) + 1)
        x, y = (there - here).T
        return Pose(np.c_[here, np.full(len(here), z)], turn_z(np.degrees(np.arctan2(-x, y))))

    def travel(self, crank) -> np.ndarray:
        """Links that have gone by at a crank angle: one for each tooth of the crank sprocket."""
        return np.atleast_1d(np.asarray(crank, dtype=float)) / 360 * self.teeth["crank"]


def front(m: Mechanism) -> float:
    """The front face of the block, where the timing cover bolts on."""
    return shoulder(m) + m.spec["block.front_gap"]


def floor(m: Mechanism) -> float:
    """The bottom of the pocket in that face, which holds the chain and everything it runs on."""
    return front(m) - m.spec["block.timing_pocket"]


def plane(m: Mechanism) -> float:
    """The middle of the chain, along the crank."""
    return floor(m) + m.spec["chain.forward"]


def shoulder(m: Mechanism) -> float:
    """The front of the first main journal, which the crank sprocket sits against."""
    return (m.spec["block.bore_spacing"] + m.spec["crank.main_journal_width"]) / 2


def cam_front(m: Mechanism) -> float:
    """The front end of the cam, just behind the plate that holds it in."""
    return floor(m) - m.spec["cam.nose_gap"]


def _teeth(m: Mechanism, which: str, phase: float) -> b.Part:
    """A toothed disc with a gap at the top, turned by `phase` radians. Each gap is an arc with a straight flank up each side."""
    s, drive = m.spec, Drive(m)
    r, n = drive.radius[which], drive.teeth[which]
    gap, lean, tip = s["chain.roller"] / 2 + s["chain.roller_gap"], math.radians(s["sprocket.flank"]), r + s["sprocket.tooth_height"]
    foot, up = np.array([gap * math.cos(lean), r - gap * math.sin(lean)]), np.array([math.sin(lean), math.cos(lean)])
    # How far up the flank the tooth's tip circle is.
    along = foot @ up
    top = foot + (math.sqrt(along**2 - foot @ foot + tip**2) - along) * up
    outline = []
    for k in range(n):
        a = phase + 2 * math.pi * k / n
        turn = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        middle, spin = turn @ [0, r], math.degrees(a)
        outline += [tuple(turn @ top), Arc(tuple(middle), gap, spin - s["sprocket.flank"], spin - 180 + s["sprocket.flank"]), tuple(turn @ (top * [-1, 1]))]
    return prism(outline, s["sprocket.tooth_width"], plane(m))


def crank_sprocket(m: Mechanism) -> b.Part:
    s, start = m.spec, shoulder(m)
    long = s["sprocket.crank_length"]
    shape = _teeth(m, "crank", 0) + rod_z(s["sprocket.crank_hub"] / 2, long, z=start + long / 2)
    shape -= rod_z(s["crank.snout"] / 2, 2 * long, z=start + long / 2)
    side = s["crank.key_width"] / 2 + s["sprocket.key_gap"]
    return shape - box(-side, side, 0, s["crank.snout"] / 2 + s["crank.key_rise"] + s["sprocket.key_gap"], 2 * long, start + long / 2)


def cam_bolt_spots(m: Mechanism) -> list[tuple[float, float]]:
    """One bolt straight down, the others evenly around."""
    s = m.spec
    n, r = round(s["sprocket.cam_bolts"]), s["sprocket.cam_bolt_circle"] / 2
    return [(r * math.sin(2 * math.pi * k / n), -r * math.cos(2 * math.pi * k / n)) for k in range(n)]


def cam_bolt_seat(m: Mechanism) -> float:
    return plane(m) + m.spec["sprocket.tooth_width"] / 2


def cam_bolt_holes(m: Mechanism) -> list[b.Part]:
    """Through the sprocket and into the cam, a little past the end of each bolt."""
    s = m.spec
    long = s["sprocket.cam_bolt_length"] / MM + s["block.hole_end"]
    return [rod_z(s["sprocket.cam_bolt_size"] / MM / 2 + s["head.thread_gap"], 2 * long, x, y, cam_bolt_seat(m)) for x, y in cam_bolt_spots(m)]


def cam_sprocket(m: Mechanism) -> b.Part:
    s, start = m.spec, cam_front(m)
    end, long = cam_bolt_seat(m), 1
    shape = _teeth(m, "cam", Drive(m).cam_phase) + rod_z(s["sprocket.cam_hub"] / 2, end - start, z=(start + end) / 2)
    cuts = [*cam_bolt_holes(m), rod_z(s["sprocket.cam_bore"] / 2, 2 * long, z=end)]
    n, r = round(s["sprocket.cam_holes"]), s["sprocket.cam_hole_circle"] / 2
    for k in range(n):
        a = 2 * math.pi * k / n
        cuts.append(rod_z(s["sprocket.cam_hole"] / 2, 2 * long, r * math.sin(a), -r * math.cos(a), end))
    return shape - cuts


def cam_sprocket_bolt(m: Mechanism) -> b.Part:
    """Origin under the bolt's head, which points up +Y."""
    s = m.spec
    thick = s["head_bolt.flange_thickness"]
    shape = rod_y(s["sprocket.cam_bolt_size"] / MM / 2, -s["sprocket.cam_bolt_length"] / MM, 0) + rod_y(s["sprocket.cam_bolt_flange"] / 2, 0, thick)
    return shape + hex_y(s["sprocket.cam_bolt_hex"], thick, thick + s["sprocket.cam_bolt_head"])


def link(m: Mechanism, outer: bool) -> b.Part:
    """Two plates, joined by the rollers of an inner link or the pins of an outer one. Origin at one pin, the next at +Y."""
    s = m.spec
    pitch, round_, thick = s["chain.pitch"], s["chain.plate_height"] / 2, s["chain.plate"]
    inside = s["chain.inner_width"] / 2 + (thick + s["chain.plate_gap"] if outer else 0)
    outline = [Arc((0, pitch), round_, 0, 180), Arc((0, 0), round_, 180, 360)]
    shape = prism(outline, thick, inside + thick / 2) + prism(outline, thick, -inside - thick / 2)
    if outer:
        return shape + [rod_z(s["chain.pin"] / 2, 2 * (inside + thick + s["chain.pin_end"]), y=y) for y in (0, pitch)]
    shape += [rod_z(s["chain.roller"] / 2, 2 * inside, y=y) for y in (0, pitch)]
    return shape - [rod_z((s["chain.pin"] + s["chain.pin_gap"]) / 2, 1, y=y) for y in (0, pitch)]


MAKERS = {
    "crank_sprocket": crank_sprocket, "cam_sprocket": cam_sprocket, "cam_sprocket_bolt": cam_sprocket_bolt,
    "link_inner": partial(link, outer=False), "link_outer": partial(link, outer=True),
}
