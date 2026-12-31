"""Every pair of parts, checked through the full cycle. `uv run ls6-check` writes the report.

Each pair is one of four kinds:
  gap      must never touch. Smallest mesh distance at every crank degree.
  fit      a shaft in a bore, 0.0003 to 0.001 apart. No mesh contact at any degree.
  contact  always touching. Moved apart by TOUCH they must clear, and pressed together by TOUCH
           they must meet. So parts that overlap fail, and so do parts that float free. The whole
           of both parts is tested, not just the contact.
  fixed    move as one, so their placement never changes.
Mesh contact only sees surfaces crossing. Exact CAD overlap, at SAMPLES, covers everything else:
one part wholly inside another, and mesh error in the tight fits.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations

import build123d as b
import fcl
import numpy as np

from . import parts
from .export import source_hash
from .glb import METERS, mesh_shape
from .kinematics import VALVES, Mechanism
from .spec import ROOT, load

REPORT = ROOT / "reports" / "clearance.md"
MESH = (0.004, 0.15)  # mm, radians
SPRING_MESH = (0.08, 0.6)
MESH_ERROR, SPRING_ERROR = 0.0005, 0.005  # inches
TOUCH = 0.0005  # inches
FAR = 0.25  # inches; wider gaps are only reported as wider than this
TINY = 1e-6  # cubic inches of CAD overlap treated as numerical noise
SAMPLES = (0, 90, 180, 245, 363, 480)  # top, middle and bottom of stroke, both peaks, overlap
WORKERS = 6

BLOCK = "block"
NAMES = ["crank", "rod", "pin", "piston", "cam"] + [
    f"{part}_{v}" for v in VALVES
    for part in ("lifter", "pushrod", "rocker", "trunnion", "valve", "retainer", "spring")
] + [BLOCK]
FIXED = {("rod", "pin")} | {(f"valve_{v}", f"retainer_{v}") for v in VALVES}
FITS = {("crank", "rod"), ("pin", "piston"), ("piston", BLOCK)} | {(f"rocker_{v}", f"trunnion_{v}") for v in VALVES}
# (still, moved): which way along the moved part's own Y axis takes it out of contact.
CONTACTS = {
    pair: way
    for v in VALVES
    for pair, way in {
        ("cam", f"lifter_{v}"): 1,
        (f"lifter_{v}", f"pushrod_{v}"): 1,
        (f"rocker_{v}", f"pushrod_{v}"): -1,
        (f"rocker_{v}", f"valve_{v}"): -1,
        (f"spring_{v}", f"retainer_{v}"): 1,
    }.items()
}


def kind(a: str, c: str) -> str:
    for name, group in (("fixed", FIXED), ("fit", FITS), ("contact", CONTACTS)):
        if (a, c) in group or (c, a) in group:
            return name
    return "gap"


def _ordered(a: str, c: str) -> tuple[str, str]:
    known = FIXED | FITS | set(CONTACTS)
    return (c, a) if (c, a) in known else (a, c)


PAIRS = [_ordered(a, c) for a, c in combinations(NAMES, 2)]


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

    @property
    def ok(self) -> bool:
        return not (self.hits or self.loose or self.overlap > TINY)

    def merge(self, other: Result) -> Result:
        near = min(self, other, key=lambda r: r.inches)
        return Result(
            self.a, self.b, self.kind, near.inches, near.crank, self.hits + other.hits,
            self.loose + other.loose, max(self.overlap, other.overlap),
        )


def _model(points: np.ndarray, triangles: np.ndarray) -> fcl.CollisionObject:
    model = fcl.BVHModel()
    model.beginModel(len(points), len(triangles))
    model.addSubModel(points, triangles)
    model.endModel()
    return fcl.CollisionObject(model)


def _matrix(q: np.ndarray) -> np.ndarray:
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


class Part:
    """One part's CAD shape and collision mesh. Springs get a new mesh for each lift."""

    def __init__(self, m: Mechanism, name: str):
        self.m, self.name = m, name
        base, _, v = name.partition("_")
        self.valve = v
        self.spring = parts.Spring(m) if base == "spring" else None
        self.shape = parts.make(m, name)
        self._lift, self._object = 0.0, None

    @cached_property
    def mesh(self):
        mesh = mesh_shape(self.shape, *(SPRING_MESH if self.spring else MESH))
        return mesh.points.astype(float) / METERS, mesh.triangles

    @cached_property
    def squeeze(self) -> np.ndarray:
        """How far each spring point moves per inch of lift. Compression is linear."""
        return self.spring.morph(self.mesh[0], 1.0)

    @cached_property
    def corners(self) -> np.ndarray:
        low, high = self.mesh[0].min(axis=0), self.mesh[0].max(axis=0)
        return np.array([[(low, high)[i >> k & 1][k] for k in range(3)] for i in range(8)])

    def object(self, lift: float) -> fcl.CollisionObject:
        points, triangles = self.mesh
        if self.spring is None:
            lift = 0.0
        if self._object is None or lift != self._lift:
            if lift:
                points = points + lift * self.squeeze
            self._object, self._lift = _model(points, triangles), lift
        return self._object


class Checker:
    def __init__(self, m: Mechanism, pairs=PAIRS):
        self.m, self.pairs = m, [_ordered(*p) for p in pairs]
        self.parts = {n: Part(m, n) for n in {n for p in self.pairs for n in p}}

    def run(self, crank: np.ndarray, exploded: bool = False) -> list[Result]:
        """`exploded` pulls the parts fully apart, where every pair of drawn parts must be clear."""
        pairs = [p for p in self.pairs if not (exploded and BLOCK in p)]
        crank = np.asarray(crank, dtype=float)
        poses = self.m.poses(crank)
        poses[BLOCK] = poses["bore"]
        lifts = {v: self.m.valve_lift(self.m.lobe_lift(v, crank)) for v in VALVES}
        # Apart, the only question is whether any two parts touch, which is what a fit tests.
        kinds = {p: "fit" if exploded else kind(*p) for p in pairs}
        best = {p: Result(*p, kinds[p]) for p in pairs}
        shift = {n: self.m.explode_shift(n) if exploded and n != BLOCK else 0.0 for n in self.parts}
        for i, angle in enumerate(crank):
            turn = {n: _matrix(poses[n].rotation[i]) for n in self.parts}
            spot = {n: poses[n].position[i] + shift[n] for n in self.parts}
            box = {n: self._boxes(self.parts[n].corners @ turn[n].T + spot[n]) for n in self.parts}
            objects = {}

            def put(n, shift=0.0):
                if n not in objects:
                    lift = float(lifts[self.parts[n].valve][i]) if self.parts[n].spring else 0.0
                    objects[n] = self.parts[n].object(lift)
                objects[n].setTransform(fcl.Transform(turn[n], spot[n] + shift * turn[n][:, 1]))
                return objects[n]

            for p in pairs:
                one = self._step(p, best[p], angle, box, put)
                if one is not None:
                    best[p] = best[p].merge(one)
            if angle in SAMPLES and not exploded:
                for p in pairs:
                    if self._apart(box, p) <= 0:
                        volume = self._overlap(p, turn, spot, lifts, i)
                        best[p] = best[p].merge(Result(*p, kind(*p), overlap=volume))
        return list(best.values())

    def _step(self, p, so_far: Result, angle, box, put) -> Result | None:
        a, c = p
        if so_far.kind == "fixed":
            return None
        if so_far.kind == "fit":
            if self._apart(box, p) > 0:
                return None
            return Result(a, c, "fit", hits=int(_touching(put(a), put(c))))
        if so_far.kind == "contact":
            way = CONTACTS[p] * TOUCH
            overlaps = _touching(put(a), put(c, way))
            meets = _touching(put(a), put(c, -way))
            return Result(a, c, "contact", hits=int(overlaps), loose=int(not meets))
        if self._apart(box, p) >= min(FAR, so_far.inches):
            return None
        gap = fcl.distance(put(a), put(c), fcl.DistanceRequest(), fcl.DistanceResult())
        if gap <= 0:
            return Result(a, c, "gap", 0.0, angle, hits=1)
        return Result(a, c, "gap", gap, angle) if gap < FAR else None

    @staticmethod
    def _boxes(corners):
        """Axis-aligned bounds in the engine frame and in one turned 45 degrees with the bank."""
        k = np.sqrt(0.5)
        x, y, z = corners.T
        all_ = np.c_[x, y, z, k * (x - y), k * (x + y)]
        return all_.min(axis=0), all_.max(axis=0)

    @staticmethod
    def _apart(box, p) -> float:
        """The parts are at least this far apart. Zero or less when their boxes overlap."""
        (low_a, high_a), (low_c, high_c) = box[p[0]], box[p[1]]
        return float(np.maximum(low_a - high_c, low_c - high_a).max())

    def _overlap(self, p, turn, spot, lifts, i) -> float:
        """Exact CAD overlap. Contacts are moved apart by TOUCH, as in the mesh test."""
        placed = []
        for n in p:
            part, shape = self.parts[n], self.parts[n].shape
            if part.spring:
                if lifts[part.valve][i] > 1e-6:
                    return 0.0  # CAD only has the closed spring; the mesh test covers the rest
            move = spot[n] + (CONTACTS[p] * TOUCH * turn[n][:, 1] if p in CONTACTS and n == p[1] else 0)
            plane = b.Plane(origin=tuple(move), x_dir=tuple(turn[n][:, 0]), z_dir=tuple(turn[n][:, 2]))
            placed.append(shape.moved(plane.location))
        shared = placed[0].intersect(placed[1])
        if shared is None:
            return 0.0
        pieces = shared if isinstance(shared, (list, tuple)) else [shared]
        return float(sum(abs(s.volume) for piece in pieces for s in piece.solids()))


def _touching(one, two) -> bool:
    return fcl.collide(one, two, fcl.CollisionRequest(), fcl.CollisionResult()) > 0


def smallest_gap(m: Mechanism, a: str, c: str, crank=None) -> Result:
    crank = np.arange(m.spec.raw["cycle"]["period"]) if crank is None else crank
    return Checker(m, [(a, c)]).run(crank)[0]


def shares(m: Mechanism, count: int) -> list[np.ndarray]:
    """Every whole degree dealt into `count` shares, with the slow CAD samples spread evenly."""
    crank = np.arange(m.spec.raw["cycle"]["period"])
    dealt = np.r_[SAMPLES, np.setdiff1d(crank, SAMPLES)]
    return [dealt[k::count] for k in range(count)]


def _chunk(job) -> list[Result]:
    m, crank = job
    return Checker(m).run(crank)


def check_all(m: Mechanism, workers: int = WORKERS) -> list[Result]:
    """Every pair at every degree, split across processes."""
    jobs = [(m, share) for share in shares(m, workers)]
    with ProcessPoolExecutor(workers) as pool:
        done = list(pool.map(_chunk, jobs))
    out = done[0]
    for more in done[1:]:
        out = [x.merge(y) for x, y in zip(out, more)]
    return out


def clearance_report(m: Mechanism, results: list[Result]) -> str:
    labels = {k: p["label"] for k, p in m.spec.raw["parts"].items()} | {BLOCK: "Bore and deck"}
    name = lambda r: f"{labels[r.a]} to {labels[r.b][0].lower() + labels[r.b][1:]}"  # noqa: E731
    by = {k: [r for r in results if r.kind == k] for k in ("gap", "fit", "contact", "fixed")}
    near = sorted((r for r in by["gap"] if np.isfinite(r.inches)), key=lambda r: r.inches)
    bad = [r for r in results if not r.ok]
    spring = parts.Spring(m)
    full = max(float(m.valve_lift(m.lobes[v].peak)[0]) for v in VALVES)
    lines = [
        "# Intersection check",
        "",
        f"Generated by `uv run ls6-check`. Do not edit. Inches. Sources: `{source_hash()[:16]}`",
        "",
        f"**{len(results)} pairs, every 1 degree through 720: "
        + (f"{len(bad)} FAILED.**" if bad else "no parts intersect.**"),
        "",
        "Most part shapes are estimates, so this shows that the model does not intersect. These are",
        "not clearances for a real LS6.",
        "",
        "## Parts that must never touch",
        "",
        f"Mesh distance, good to {MESH_ERROR} (springs {SPRING_ERROR}). {len(by['gap']) - len(near)} more pairs never come within {FAR}.",
        "",
        "| Parts | Smallest gap | At crank | Result |",
        "|---|---|---|---|",
    ]
    for r in near:
        lines.append(f"| {name(r)} | {r.inches:.4f} | {r.crank:.0f} | {_verdict(r)} |")
    lines += [
        "", "## Running fits", "",
        "No contact at any degree, and no exact CAD overlap at the sampled angles.", "",
        "| Parts | Result |", "|---|---|", *(f"| {name(r)} | {_verdict(r)} |" for r in by["fit"]),
        "", "## Contacts", "",
        f"Touching to within {TOUCH} at every degree, and clear everywhere else.", "",
        "| Parts | Result |", "|---|---|", *(f"| {name(r)} | {_verdict(r)} |" for r in by["contact"]),
        "", "## Fixed together", "",
        "| Parts | Result |", "|---|---|", *(f"| {name(r)} | {_verdict(r)} |" for r in by["fixed"]),
        "", "## Spring", "",
        f"Space between active coils: {spring.coil_gap(0):.4f} closed, {spring.coil_gap(full / 2):.4f} at half lift, "
        f"{spring.coil_gap(full):.4f} at full lift.",
    ]
    return "\n".join(lines) + "\n"


def _verdict(r: Result) -> str:
    if r.ok:
        return "clear" if r.kind != "contact" else "touching"
    found = [f"overlaps at {r.hits} degrees"] * bool(r.hits) + [f"open at {r.loose} degrees"] * bool(r.loose)
    found += [f"CAD overlap {r.overlap:.2g} cu in"] * (r.overlap > TINY)
    return "**" + ", ".join(found) + "**"


def main() -> None:
    m = Mechanism(load())
    results = check_all(m)
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(clearance_report(m, results), encoding="utf-8", newline="\n")
    print(REPORT.read_text(encoding="utf-8"))
    if not all(r.ok for r in results):
        raise SystemExit("Some parts intersect or do not meet. See reports/clearance.md.")
