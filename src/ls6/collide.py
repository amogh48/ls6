"""Every pair of pieces in the engine, checked through the full cycle. `uv run ls6-check` writes the report.

Each pair is one of five kinds:
  gap      must never touch. Smallest mesh distance at every crank degree.
  fit      a running fit, a few thousandths apart or less. No mesh contact at any degree.
  contact  always touching. Moved apart by TOUCH they must clear, and pressed together by TOUCH
           they must meet. So parts that overlap fail, and so do parts that float free. The whole
           of both parts is tested, not just the contact.
  seat     a valve and its head. Moved TOUCH toward open the valve must always clear, and pressed
           TOUCH the other way it must meet the head whenever it is closed.
  fixed    pressed or clamped together, so they move as one and share a surface.
Mesh contact only sees surfaces crossing. Exact CAD overlap, at SAMPLES, covers everything else:
one part wholly inside another, and mesh error in the tight fits.

Many pairs repeat. Cylinder 5's piston and valve meet exactly as cylinder 1's do, only later. Pairs
are grouped only when their shapes match and their relative motion is equal at every degree, to
SAME. One pair of each group is then tested. Any pair that moves differently is tested itself. Pairs
that never move against each other look the same at every degree, so one degree settles them.

A gap can only close as fast as the parts move. Once it is measured, it isn't measured again until
they have moved far enough that it could set a new record. That skips work, never a possible hit.
"""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from functools import lru_cache

import build123d as b
import fcl
import numpy as np

from . import castings, parts
from .export import source_hash
from .glb import METERS, mesh_shape
from .kinematics import VALVES, Mechanism
from .layout import Body, Engine
from .spec import ROOT, load

REPORT = ROOT / "reports" / "clearance.md"
MESH = (0.004, 0.15)  # mm, radians
FREE = (0.05, 0.3)  # the same, for a casting's port walls
SPRING_MESH = (0.08, 0.6)
MESH_ERROR, SPRING_ERROR = 0.0005, 0.005  # inches
TOUCH = 0.0005  # inches
FAR = 0.25  # inches; wider gaps are only reported as wider than this
SAME = 1e-9  # inches, and turn matrix entries
TINY = 1e-6  # cubic inches of CAD overlap treated as numerical noise
SAMPLES = (0, 90, 180, 245, 363, 480)  # a cylinder's top, middle and bottom of stroke, both peaks, overlap
WORKERS = 6
RUN = 20  # degrees in a row given to one worker

SOLID = ("crank", "cam", "cover_driver", "cover_passenger")  # drawn in pieces that repeat, but each one is a single part
# Relationships between pieces that serve the same cylinder, or where one serves none in particular.
# Named by role. Every other pair is a gap.
BOLTED = ("cam_plate", "chain_damper", "front_cover", "rear_cover", "valley_cover", "lifter_tray")  # each to the block, by bolts of its own
FIXED = {
    ("rod", "pin"), ("piston", "rings"), ("block", "main_bearing"), ("main_cap", "main_bearing"),
    ("main_bearing", "main_bearing"), ("block", "cam_bearing"), ("throw", "reluctor"),
    ("crank_end", "crank_sprocket"), ("crank_end", "balancer_hub"), ("crank_sprocket", "balancer_hub"), ("cam_core", "cam_sprocket"),
    ("balancer_hub", "balancer_rubber"), ("balancer_ring", "balancer_rubber"),
    ("crank_end", "flywheel"), ("flywheel", "ring_gear"), ("starter", "pinion"), ("pump_housing", "pump_plate"),
    ("front_cover", "front_seal"), ("rear_cover", "rear_seal"), ("valve_cover", "oil_filler"), ("throttle_body", "throttle_blade"),
    ("water_housing", "water_back"), ("water_impeller", "water_pulley"),
} | {(f"valve_{v}", f"retainer_{v}") for v in VALVES}
FITS = {
    ("throw", "rod"), ("pin", "piston"), ("block", "piston"), ("block", "rings"), ("gasket", "piston"),
    ("throw", "main_bearing"), ("crank_end", "main_bearing"), ("cam_core", "cam_bearing"),
    ("link_inner", "link_outer"), ("cam_core", "cam_sprocket_bolt"), ("throw", "crank_bolt"), ("crank_end", "crank_bolt"),
    ("crank_end", "flywheel_bolt"), ("block", "starter_bolt"),
    ("gasket", "head_bolt"), ("block", "head_bolt"), ("block", "cap_bolt"), ("block", "cap_stud"), ("main_cap", "side_bolt"),
    ("pump_inner", "pump_ring"), ("crank_sprocket", "pump_inner"), ("pump_housing", "pump_inner"), ("pump_housing", "pump_ring"),
    ("pump_plate", "pump_inner"), ("pump_plate", "pump_ring"), ("pump_housing", "pickup"), ("block", "pump_bolt"),
    ("cap_stud", "tray_nut"), ("block", "pan_bolt"), ("front_cover", "pan_bolt"), ("rear_cover", "pan_bolt"),
    ("cam_core", "cam_plate"), ("balancer_hub", "front_seal"), ("crank_end", "rear_seal"),
    ("head", "valve_cover_bolt"), ("valve_cover", "coil_bracket_bolt"), ("intake", "throttle_bolt"),
    ("water_housing", "water_impeller"), ("block", "water_bolt"), ("water_gasket", "water_bolt"), ("water_housing", "thermostat_bolt"),
} | {("block", f"{held}_bolt") for held in BOLTED} | {pair for v in VALVES for pair in ((f"rocker_{v}", f"trunnion_{v}"), ("block", f"lifter_{v}"), (f"lifter_{v}", "lifter_tray"))} | {(f"{k}_sprocket", f"link_{which}") for k in ("crank", "cam") for which in ("inner", "outer")}
SEATS = {("head", f"valve_{v}") for v in VALVES}
# (still, moved): which way takes the moved part out of contact, along its own Y axis or as a direction in its own frame.
CONTACTS = {
    pair: way
    for v in VALVES
    for pair, way in {
        (f"lobe_{v}", f"lifter_{v}"): 1,
        (f"lifter_{v}", f"pushrod_{v}"): 1,
        (f"rocker_{v}", f"pushrod_{v}"): -1,
        (f"rocker_{v}", f"valve_{v}"): -1,
        (f"spring_{v}", f"retainer_{v}"): 1,
        ("head", f"spring_{v}"): 1,
        ("head", f"trunnion_{v}"): 1,
    }.items()
} | {(held, f"{held}_bolt"): 1 for held in BOLTED} | {
    ("head", "head_bolt"): 1, ("gasket", "head"): 1, ("block", "gasket"): 1, ("block", "main_cap"): -1,
    ("main_cap", "cap_bolt"): 1, ("main_cap", "cap_stud"): 1, ("block", "side_bolt"): 1,
    ("block", "pump_housing"): (0, 0, 1), ("pump_housing", "pump_bolt"): 1, ("cap_stud", "tray"): -1, ("tray", "tray_nut"): 1,
    ("block", "oil_pan"): -1, ("oil_pan", "pan_bolt"): 1, ("oil_pan", "oil_filter"): -1,
    ("block", "cam_plate"): (0, 0, 1), ("block", "chain_damper"): (0, 0, 1), ("block", "front_cover"): (0, 0, 1), ("block", "rear_cover"): (0, 0, -1),
    ("front_cover", "oil_pan"): -1, ("rear_cover", "oil_pan"): -1, ("block", "valley_cover"): 1, ("block", "lifter_tray"): 1,
    ("head", "valve_cover"): 1, ("valve_cover", "valve_cover_bolt"): 1, ("valve_cover", "coil_bracket"): 1, ("coil_bracket", "coil_bracket_bolt"): 1,
    ("coil_bracket", "coil"): 1, ("head", "plug"): 1, ("plug", "wire"): 1, ("coil", "wire"): 1,
    ("intake", "throttle_body"): (0, 0, 1), ("throttle_body", "throttle_bolt"): 1,
    ("cam_sprocket", "cam_sprocket_bolt"): 1, ("balancer_hub", "crank_bolt"): 1, ("flywheel", "flywheel_bolt"): 1,
    ("starter", "starter_bolt"): 1, ("block", "starter"): -1,
    ("water_gasket", "block"): (0, 0, -1), ("water_gasket", "water_housing"): (0, 0, 1), ("water_housing", "water_bolt"): 1,
    ("water_housing", "thermostat_housing"): (0, 0, 1), ("thermostat_housing", "thermostat_bolt"): 1,
    ("head", "intake"): 1, ("intake", "fuel_rail"): 1, ("fuel_rail", "cover"): 1,
}
WAYS = CONTACTS | dict.fromkeys(SEATS, -1)
KNOWN = {p: "fixed" for p in FIXED} | {p: "fit" for p in FITS} | {p: "contact" for p in CONTACTS} | {p: "seat" for p in SEATS}
CLOSED = 1e-9  # inches of valve lift


def pair_up(one: Body, two: Body, throws) -> tuple[Body, Body, str] | None:
    """The pair in testing order, with its kind. None when both are pieces of one solid part."""
    if one.part == two.part and one.part in SOLID:
        return None
    if together(one, two):
        for a, c in ((one, two), (two, one)):
            if (a.role, c.role) in KNOWN:
                return a, c, KNOWN[a.role, c.role]
    a, c = sorted((one, two), key=lambda x: (x.shape, x.name))
    if a.role == c.role == "rod" and a.cylinders | c.cylinders in throws:
        return a, c, "fit"  # two rods run side by side on one journal
    return a, c, "gap"


def together(one: Body, two: Body) -> bool:
    """Whether two pieces could be fitted to each other: same cylinder, same place along the crank, or links joined by a pin."""
    if one.pins and two.pins:
        return bool(one.pins & two.pins)
    if one.pins or two.pins:
        return True
    if one.cylinders and two.cylinders:
        return bool(one.cylinders & two.cylinders)
    places = {x.where.partition(".")[0] for x in (one, two)} - {""}
    return len(places) < 2


@dataclass(frozen=True)
class Result:
    a: str
    b: str
    kind: str
    inches: float = np.inf  # smallest gap; infinite if never nearer than FAR
    crank: float = 0.0
    hits: int = 0  # crank samples where the parts overlap
    loose: int = 0  # crank samples where a contact is open
    overlap: float = 0.0  # largest exact CAD overlap, cubic inches
    tested: int = 0  # crank samples looked at
    also: tuple[tuple[str, str], ...] = field(default=(), repr=False)  # pairs that move identically

    @property
    def ok(self) -> bool:
        return not (self.hits or self.loose or self.overlap > TINY)

    @property
    def count(self) -> int:
        return 1 + len(self.also)

    def merge(self, other: Result) -> Result:
        near = min(self, other, key=lambda r: r.inches)
        return replace(
            self, inches=near.inches, crank=near.crank, hits=self.hits + other.hits, loose=self.loose + other.loose,
            overlap=max(self.overlap, other.overlap), tested=self.tested + other.tested,
        )


# ------------------------------------------------------------------ shapes


def _model(points: np.ndarray, triangles: np.ndarray) -> fcl.BVHModel:
    model = fcl.BVHModel()
    model.beginModel(len(points), len(triangles))
    model.addSubModel(points, triangles)
    model.endModel()
    return model


class Shape:
    """One shape's CAD solid and collision mesh, used by every copy of it."""

    def __init__(self, m: Mechanism, name: str):
        self.solid = parts.make(m, name)
        mesh = mesh_shape(self.solid, *(SPRING_MESH if name == "spring" else MESH), free=FREE if name in castings.CAST else None)
        self.points, self.triangles = mesh.points.astype(float) / METERS, mesh.triangles
        # Spring compression is linear, so one inch of it scales to any lift.
        self.squeeze = parts.Spring(m).morph(self.points, 1.0) if name == "spring" else None
        low, high = self.points.min(axis=0), self.points.max(axis=0)
        self.corners = np.array([[(low, high)[i >> k & 1][k] for k in range(3)] for i in range(8)])
        self.model = lru_cache(maxsize=4)(self._at)

    def _at(self, lift: float) -> fcl.BVHModel:
        return _model(self.points + lift * self.squeeze if lift else self.points, self.triangles)


# ------------------------------------------------------------------- pairs


@dataclass
class Group:
    """Pairs with the same shapes and the same relative motion. Only the first is tested."""

    a: int
    b: int
    kind: str
    late: int  # degrees by which the first pair's cylinder runs behind cylinder 1
    still: bool  # neither moves as seen from the other
    also: list[tuple[int, int]] = field(default_factory=list)


class Checker:
    """`only` limits the work to some pairs, by body name. `bodies` replaces the engine's own."""

    def __init__(self, m: Mechanism, only=None, exploded: bool = False, bodies: list[Body] | None = None):
        self.engine, self.exploded = Engine(m), exploded
        self.period = self.engine.period
        self.bodies = bodies or self.engine.bodies(np.arange(self.period), exploded)
        if only is not None:
            wanted = {n for pair in only for n in pair}
            missing = wanted - {x.name for x in self.bodies}
            if missing:
                raise ValueError(f"no such piece: {sorted(missing)}")
            self.bodies = [x for x in self.bodies if x.name in wanted]
        self.shapes = {n: Shape(m, n) for n in dict.fromkeys(x.shape for x in self.bodies)}
        self._bound()
        self._pair(None if only is None else {frozenset(p) for p in only})

    def _bound(self) -> None:
        """Bounds of each body at each degree, along the engine's axes and turned 45 degrees with the banks."""
        k, low, high = np.sqrt(0.5), [], []
        for x in self.bodies:
            w = np.einsum("nij,cj->nci", x.turn, self.shapes[x.shape].corners) + x.spot[:, None]
            along = np.stack([w[..., 0], w[..., 1], w[..., 2], k * (w[..., 0] - w[..., 1]), k * (w[..., 0] + w[..., 1])], axis=-1)
            low.append(along.min(axis=1))
            high.append(along.max(axis=1))
        self.low, self.high = np.array(low), np.array(high)

    def apart(self, a: int, c: int) -> np.ndarray:
        """At each degree, the bodies are at least this far apart. Zero or less when their boxes overlap."""
        return np.maximum(self.low[a] - self.high[c], self.low[c] - self.high[a]).max(axis=-1)

    def _pair(self, only) -> None:
        throws = {x.cylinders for x in self.bodies if x.role == "throw"}
        fires = {c.number: c.fires for c in self.engine.cylinders}
        index = {x.name: i for i, x in enumerate(self.bodies)}
        if len(index) != len(self.bodies):
            raise ValueError("two pieces have the same name, so one would be tested in the other's place")
        self.groups, self.never, seen = [], [], defaultdict(list)
        for i, one in enumerate(self.bodies):
            for two in self.bodies[i + 1 :]:
                if only is not None and frozenset((one.name, two.name)) not in only:
                    continue
                pair = pair_up(one, two, throws)
                if pair is None:
                    continue
                a, c, kind = pair
                # Fully apart, the only question is whether any two parts touch. Pieces joined into one part stay joined.
                kind = "fit" if self.exploded and not (kind == "fixed" and a.part == c.part) else kind
                p, q = index[a.name], index[c.name]
                if kind == "gap" and self.apart(p, q).min() >= FAR:
                    self.never.append((a.name, c.name))
                    continue
                if self.exploded and self.apart(p, q).min() > 0:
                    self.never.append((a.name, c.name))
                    continue
                owner = next((x for x in (a, c) if len(x.cylinders) == 1), None)
                late = fires[next(iter(owner.cylinders))] if owner else 0
                motion = self._relative(a, c, late)
                for group, known in seen[a.shape, c.shape, kind]:
                    if np.abs(known - motion).max() < SAME:
                        group.also.append((p, q))
                        break
                else:
                    group = Group(p, q, kind, late, still=bool(np.ptp(motion, axis=0).max() < SAME))
                    self.groups.append(group)
                    seen[a.shape, c.shape, kind].append((group, motion))

    @staticmethod
    def _relative(a: Body, c: Body, late: int) -> np.ndarray:
        """Where c is as seen from a, and how far any spring is squeezed, from their own cylinder's top center."""
        back = a.turn.transpose(0, 2, 1)
        columns = [(back @ c.turn).reshape(len(back), 9), np.einsum("nij,nj->ni", back, c.spot - a.spot)]
        columns += [x.lift[:, None] for x in (a, c) if x.lift is not None]
        return np.roll(np.hstack(columns), -late, axis=0)

    # ----------------------------------------------------------------- run

    def blank(self) -> list[Result]:
        name = lambda i: self.bodies[i].name  # noqa: E731
        return [Result(name(g.a), name(g.b), g.kind, also=tuple((name(p), name(q)) for p, q in g.also)) for g in self.groups]

    def run_share(self, share: int, count: int) -> list[Result]:
        """One of `count` equal parts of the whole check, with the pairs that never move dealt out too."""
        still = [k for k, g in enumerate(self.groups) if g.still]
        return self.run(shares(self.engine.m, count)[share], still[share::count])

    def run(self, crank, still=None) -> list[Result]:
        """One result per group, over these whole degrees. `still` picks which unmoving groups to test."""
        still = range(len(self.groups)) if still is None else still
        still = {k for k in still if self.groups[k].still}
        self.objects = {}
        best = self.blank()
        crank = np.asarray(crank, dtype=int)
        boxes = [self.apart(g.a, g.b) for g in self.groups]
        moved = [None if g.still or g.kind != "gap" else self._moved(g, crank) for g in self.groups]
        least = np.full(len(self.groups), -np.inf)  # what each gap cannot be smaller than
        for i, angle in enumerate(crank):
            for k, g in enumerate(self.groups):
                if g.still and not (k in still and i == 0):
                    continue
                box = boxes[k][angle]
                if g.kind == "gap":
                    least[k] = max(box, least[k] - (0 if moved[k] is None else moved[k][i]))
                    one, least[k] = self._gap(g, best[k], angle, least[k])
                else:
                    one = self._step(g, best[k], angle, box)
                own = (angle - g.late) % self.period
                if (g.still or own in SAMPLES) and not self.exploded and box <= 0:
                    one = replace(one, overlap=self._overlap(g, angle))
                best[k] = best[k].merge(one)
        return best

    def _put(self, i: int, angle: int, along=(0, 0, 0)) -> fcl.CollisionObject:
        """A body at one degree, moved `along` in its own frame."""
        x = self.bodies[i]
        lift = 0.0 if x.lift is None else float(x.lift[angle])
        if self.objects.get(i, (None, None))[0] != lift:
            self.objects[i] = lift, fcl.CollisionObject(self.shapes[x.shape].model(lift))
        found = self.objects[i][1]
        found.setTransform(fcl.Transform(x.turn[angle], x.spot[angle] + x.turn[angle] @ np.asarray(along, dtype=float)))
        return found

    def _moved(self, g: Group, crank: np.ndarray) -> np.ndarray:
        """The furthest any point of either part can have moved, as seen from the other, since the last sample.

        Between two poses the shift of a point depends on it linearly, so a box's corners bound it.
        """
        a, c = self.bodies[g.a], self.bodies[g.b]
        corners = np.einsum("nij,kj->nki", c.turn[crank], self.shapes[c.shape].corners) + c.spot[crank][:, None]
        seen = np.einsum("nji,nkj->nki", a.turn[crank], corners - a.spot[crank][:, None])
        out = np.linalg.norm(np.diff(seen, axis=0), axis=2).max(axis=1)
        for x in (a, c):
            if x.lift is not None:
                out = out + np.abs(np.diff(x.lift[crank])) * np.linalg.norm(self.shapes[x.shape].squeeze, axis=1).max()
        return np.r_[np.inf, out + SAME]

    def _gap(self, g: Group, so_far: Result, angle: int, least: float) -> tuple[Result, float]:
        """The gap at one degree, and what it cannot be smaller than."""
        out = Result(so_far.a, so_far.b, g.kind, tested=1)
        if least >= min(FAR, so_far.inches):
            return out, least
        gap = fcl.distance(self._put(g.a, angle), self._put(g.b, angle), fcl.DistanceRequest(), fcl.DistanceResult())
        if gap <= 0:
            return replace(out, inches=0.0, crank=float(angle), hits=1), 0.0
        return (replace(out, inches=gap, crank=float(angle)) if gap < FAR else out), gap

    def _step(self, g: Group, so_far: Result, angle: int, bound: float) -> Result:
        out = Result(so_far.a, so_far.b, g.kind, tested=1)
        if g.kind == "fixed":
            return out
        if g.kind == "fit":
            return out if bound > 0 else replace(out, hits=int(_touching(self._put(g.a, angle), self._put(g.b, angle))))
        if g.kind == "seat":
            shut = np.linalg.norm(self.bodies[g.b].spot[angle] - self.home(g.b)) < CLOSED
            overlaps = _touching(self._put(g.a, angle), self._put(g.b, angle, self._way(g) * TOUCH))
            meets = not shut or _touching(self._put(g.a, angle), self._put(g.b, angle, -self._way(g) * TOUCH))
            return replace(out, hits=int(overlaps), loose=int(not meets))
        way = self._way(g) * TOUCH
        overlaps = _touching(self._put(g.a, angle), self._put(g.b, angle, way))
        meets = _touching(self._put(g.a, angle), self._put(g.b, angle, -way))
        return replace(out, hits=int(overlaps), loose=int(not meets))

    def _way(self, g: Group) -> np.ndarray:
        """The direction that takes a contact apart, in the second part's own frame."""
        way = WAYS[self.bodies[g.a].role, self.bodies[g.b].role] if g.kind in ("contact", "seat") else 0
        return np.array(way if isinstance(way, tuple) else (0, way, 0), dtype=float)

    def home(self, i: int) -> np.ndarray:
        """Where a valve sits when closed: the furthest up its own stem it ever goes."""
        x = self.bodies[i]
        return x.spot[np.argmax(np.einsum("ni,ni->n", x.spot, x.turn[:, :, 1]))]

    def _overlap(self, g: Group, angle: int) -> float:
        """Exact CAD overlap. Contacts are moved apart by TOUCH, as in the mesh test."""
        placed = []
        for i, along in ((g.a, np.zeros(3)), (g.b, self._way(g) * TOUCH)):
            x = self.bodies[i]
            if x.lift is not None and x.lift[angle] > 1e-6:
                return 0.0  # CAD only has the closed spring; the mesh test covers the rest
            turn = x.turn[angle]
            plane = b.Plane(origin=tuple(x.spot[angle] + turn @ along), x_dir=tuple(turn[:, 0]), z_dir=tuple(turn[:, 2]))
            placed.append(self.shapes[x.shape].solid.moved(plane.location))
        shared = placed[0].intersect(placed[1])
        if shared is None:
            return 0.0
        pieces = shared if isinstance(shared, (list, tuple)) else [shared]
        return float(sum(abs(s.volume) for piece in pieces for s in piece.solids()))


def _touching(one, two) -> bool:
    return fcl.collide(one, two, fcl.CollisionRequest(), fcl.CollisionResult()) > 0


def smallest_gap(m: Mechanism, a: str, c: str, crank=None) -> Result:
    checker = Checker(m, [(a, c)])
    if not checker.groups:
        return Result(a, c, "gap")
    return checker.run(range(checker.period) if crank is None else crank)[0]


def shares(m: Mechanism, count: int) -> list[np.ndarray]:
    """Every whole degree dealt into `count` shares, in runs, with the slow CAD samples spread evenly."""
    engine = Engine(m)
    slow = [(at + c.fires) % engine.period for at in SAMPLES for c in engine.cylinders]
    runs = np.split(np.arange(engine.period), range(RUN, engine.period, RUN))
    runs.sort(key=lambda run: -np.isin(slow, run).sum())
    return [np.concatenate(runs[k::count]) for k in range(count)]


def _chunk(job) -> tuple[list[Result], int]:
    m, share, count = job
    checker = Checker(m)
    return checker.run_share(share, count), len(checker.never)


def check_all(m: Mechanism, workers: int = WORKERS) -> tuple[list[Result], int]:
    """Every group at every degree, split across processes. Also how many pairs never come near."""
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(_chunk, [(m, share, workers) for share in range(workers)]))
    out = done[0][0]
    for more, _ in done[1:]:
        out = [x.merge(y) for x, y in zip(out, more, strict=True)]
    return out, done[0][1]


# ------------------------------------------------------------------ report


def clearance_report(m: Mechanism, results: list[Result], never: int) -> str:
    raw = m.spec.raw["parts"]
    lobes = {f"lobe_{v}": f"{v.capitalize()} lobe" for v in VALVES}
    bodies = {x.name: x for x in Engine(m).bodies(np.zeros(1))}

    def one(name):
        x = bodies[name]
        return lobes.get(x.role, raw[x.part]["label"])

    def named(name):
        x = bodies[name]
        return f"{one(name)} {min(x.cylinders)}" if len(x.cylinders) == 1 else one(name)

    def line(r):
        return f"{named(r.a)} to {named(r.b)[0].lower() + named(r.b)[1:]}"

    def by_part(rows):
        """One line for each two parts, naming the tightest of its pairs. A failure always keeps its own line."""
        out = {}
        for r in sorted(rows, key=lambda r: r.inches):
            key = frozenset((one(r.a), one(r.b))) if r.ok else (r.a, r.b)
            out[key] = replace(out[key], also=out[key].also + ((r.a, r.b), *r.also)) if key in out else r
        return list(out.values())

    by = {k: [r for r in results if r.kind == k] for k in ("gap", "fit", "contact", "seat", "fixed")}
    far = never + sum(r.count for r in by["gap"] if not np.isfinite(r.inches))
    near = by_part(r for r in by["gap"] if np.isfinite(r.inches))
    bad = [r for r in results if not r.ok]
    pairs = never + sum(r.count for r in results)
    spring = parts.Spring(m)
    table = lambda kind: [f"| {line(r)} | {r.count} | {_verdict(r)} |" for r in by_part(by[kind])]  # noqa: E731
    return "\n".join([
        "# Intersection check",
        "",
        f"Generated by `uv run ls6-check`. Do not edit. Inches. Sources: `{source_hash()[:16]}`",
        "",
        f"**{pairs:,} pairs of pieces, every 1 degree through 720: "
        + (f"{sum(r.count for r in bad)} FAILED.**" if bad else "no parts intersect.**"),
        "",
        "Most part shapes are estimates, so this shows that the model does not intersect. These are",
        "not clearances for a real LS6.",
        "",
        "Numbers after a part are its cylinder. Pairs with the same shapes and exactly the same relative",
        "motion are tested once. *Pairs* says how many each line covers, and the line names the tightest.",
        "",
        "## Parts that must never touch",
        "",
        f"Mesh distance, good to {MESH_ERROR} (springs {SPRING_ERROR}). {far:,} more pairs never come within {FAR}.",
        "",
        "| Parts | Pairs | Smallest gap | At crank | Result |",
        "|---|---|---|---|---|",
        *(f"| {line(r)} | {r.count} | {r.inches:.4f} | {r.crank:.0f} | {_verdict(r)} |" for r in near),
        "", "## Running fits", "",
        "No contact at any degree, and no exact CAD overlap at the sampled angles.", "",
        "| Parts | Pairs | Result |", "|---|---|---|", *table("fit"),
        "", "## Contacts", "",
        f"Touching to within {TOUCH} at every degree, and clear everywhere else.", "",
        "| Parts | Pairs | Result |", "|---|---|---|", *table("contact"),
        "", "## Valve seats", "",
        f"Touching to within {TOUCH} whenever the valve is closed, and clear at every other degree.", "",
        "| Parts | Pairs | Result |", "|---|---|---|", *table("seat"),
        "", "## Fixed together", "",
        "| Parts | Pairs | Result |", "|---|---|---|", *table("fixed"),
        "", "## Spring", "",
        f"Space between active coils: {spring.coil_gap(0):.4f} closed, {spring.coil_gap(m.full_lift / 2):.4f} at half lift, "
        f"{spring.coil_gap(m.full_lift):.4f} at full lift.",
    ]) + "\n"


def _verdict(r: Result) -> str:
    if r.ok:
        return {"contact": "touching", "seat": "seals when closed, clear when open"}.get(r.kind, "clear")
    found = [f"overlaps at {r.hits} degrees"] * bool(r.hits) + [f"open at {r.loose} degrees"] * bool(r.loose)
    found += [f"CAD overlap {r.overlap:.2g} cu in"] * (r.overlap > TINY)
    return "**" + ", ".join(found) + "**"


def main() -> None:
    m = Mechanism(load())
    results, never = check_all(m)
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(clearance_report(m, results, never), encoding="utf-8", newline="\n")
    print(REPORT.read_text(encoding="utf-8"))
    if not all(r.ok for r in results):
        raise SystemExit("Some parts intersect or do not meet. See reports/clearance.md.")
