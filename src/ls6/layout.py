"""Where every cylinder sits, when it fires, and the pose of every piece in the engine.

kinematics.py solves cylinder 1. Every other cylinder is the same mechanism, shifted by its place
in the firing order and moved along the crank. The passenger bank is also turned half round the
vertical axis, which puts its bores, valves and lifters where they belong without mirroring any
shape. Seen from that bank the crank turns the other way, so the rod and wrist pin there are
solved with the crank angle reversed. Nothing else in a cylinder can tell the difference.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .kinematics import VALVES, Mechanism, Pose, turn_z
from .spec import SpecError

HALF_TURN = np.diag([-1.0, 1.0, -1.0])
HALF_TURN_Q = (0.0, 1.0, 0.0, 0.0)
SWINGS_WITH_CRANK = ("rod", "pin")  # lean one way or the other, depending on the crank's direction
BLOCK = "block"  # stands in for the bores and deck in the intersection check


@dataclass(frozen=True)
class Cylinder:
    number: int
    row: int  # 0 at the front
    far: bool  # on the passenger bank
    fires: int  # crank angle of its top center at the start of the power stroke


@dataclass(frozen=True)
class Piece:
    """One placed copy of a shape, fixed within a larger part."""

    shape: str
    rotation: np.ndarray  # quaternion
    position: np.ndarray
    cylinders: frozenset[int] = frozenset()  # the ones it serves
    where: str = ""  # tells apart copies that serve no cylinder


@dataclass(frozen=True)
class Body:
    """One solid piece in the engine frame, at each crank sample."""

    part: str  # name in the data file, or BLOCK
    role: str  # what it does for its cylinder: the part's name, or the shape's for a shared part
    shape: str
    cylinders: frozenset[int]
    turn: np.ndarray  # (n, 3, 3)
    spot: np.ndarray  # (n, 3) inches
    lift: np.ndarray | None = None  # (n,) inches of spring compression
    where: str = ""

    @property
    def name(self) -> str:
        return ".".join([self.role, *map(str, sorted(self.cylinders)), *([self.where] if self.where else [])])


def shape_of(part: str) -> str:
    """Intake and exhaust parts share a shape, apart from the valves themselves."""
    base = part.partition("_")[0]
    return part if base == "valve" else base


def numbers(text: str) -> list[int]:
    return [int(n) for n in text.split("-")]


def matrices(q: np.ndarray) -> np.ndarray:
    x, y, z, w = np.atleast_2d(q).T
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]).transpose(2, 0, 1)


def throw_angles(cylinders: list[Cylinder], bank: float, direction: int) -> list[float]:
    """Where each rod journal points at crank angle 0, clockwise from straight up.

    At a cylinder's top center its journal points up its own bore. Two rods share each journal,
    so both cylinders in a row must agree. They only do if the firing order, the numbering, the
    banks and the direction of rotation are all consistent.
    """
    angles: dict[int, float] = {}
    for c in cylinders:
        at = ((-bank if c.far else bank) - direction * c.fires) % 360
        if abs(angles.setdefault(c.row, at) - at) > 1e-9:
            pair = [k.number for k in cylinders if k.row == c.row]
            raise SpecError(f"cylinders {pair} share a rod journal but need it at {angles[c.row]:g} and {at:g} degrees")
    return [angles[row] for row in sorted(angles)]


class Engine:
    def __init__(self, m: Mechanism):
        self.m, s = m, m.spec
        self.period = s.raw["cycle"]["period"]
        self.step = s["block.bore_spacing"]
        order = numbers(s["layout.firing_order"])
        near, far = numbers(s["layout.driver_side"]), numbers(s["layout.passenger_side"])
        count = round(s["block.cylinders"])
        if not (sorted(order) == sorted(near + far) == list(range(1, count + 1)) and len(near) == len(far)):
            raise SpecError("the firing order and the two sides must each name every cylinder once")
        if (near[0], order[0]) != (1, 1) or self.period % count:
            raise SpecError("crank angle 0 is cylinder 1, at the front of the driver side, about to fire")
        if s["layout.driver_valves"] != "-".join(VALVES) or s["layout.passenger_valves"] != "-".join(VALVES[::-1]):
            raise SpecError("the passenger bank is the driver bank turned round, so its valve order must be the reverse")
        self.cylinders = [
            Cylinder(n, row, side is far, order.index(n) * self.period // count)
            for n in range(1, count + 1) for side in (near, far) if n in side for row in [side.index(n)]
        ]
        self.rows = len(near)
        direction = {"clockwise": 1, "counterclockwise": -1}[s["layout.rotation"]]
        self.throws = throw_angles(self.cylinders, m.bank, direction)
        if direction != 1:
            raise SpecError("kinematics.py only solves a crank that turns clockwise")

    # --------------------------------------------------------- shared parts

    def pieces(self, part: str) -> list[Piece]:
        """What a shared part is made of, in its own frame."""
        return {"crank": self._crank, "cam": self._cam}[part]()

    def _crank(self) -> list[Piece]:
        half = self.step / 2 + self.m.spec["crank.main_journal_width"] / 4
        last = -(self.rows - 1) * self.step
        serves = [frozenset(c.number for c in self.cylinders if c.row == row) for row in range(self.rows)]
        return [
            Piece("throw", turn_z(self.throws[0] - at)[0], np.array([0, 0, -row * self.step]), serves[row])
            for row, at in enumerate(self.throws)
        ] + [
            Piece("crank_end", turn_z(0)[0], np.array([0, 0, z]), where=where)
            for where, z in (("front", half), ("rear", last - half))
        ]

    def _cam(self) -> list[Piece]:
        """Each lobe's nose points up its lifter's bore when that valve is fully open."""
        m, out = self.m, [Piece("cam_core", turn_z(0)[0], np.zeros(3))]
        for c in self.cylinders:
            for v in VALVES:
                side = -m.bank if c.far else m.bank
                z = (-1 if c.far else 1) * m.lifter_z[v] - c.row * self.step
                turn = turn_z(m.bank - side + (c.fires + m.peak_at[v]) / 2)[0]
                out.append(Piece(f"lobe_{v}", turn, np.array([0, 0, z]), frozenset([c.number])))
        return out

    # ------------------------------------------------------- cylinder parts

    def frame(self, c: Cylinder) -> tuple[tuple, np.ndarray]:
        """Quaternion and position that carry cylinder 1's frame onto this cylinder."""
        return HALF_TURN_Q if c.far else (0.0, 0.0, 0.0, 1.0), np.array([0, 0, -c.row * self.step])

    def reversed(self, part: str, c: Cylinder) -> bool:
        return c.far and part in SWINGS_WITH_CRANK

    def local_poses(self, c: Cylinder, crank) -> dict[str, Pose]:
        """Poses in the cylinder's own frame, where it moves as cylinder 1 does."""
        own = (np.atleast_1d(np.asarray(crank, dtype=float)) - c.fires) % self.period
        poses = self.m.poses(own)
        if c.far:
            back = self.m.poses(-own % self.period)
            poses |= {part: back[part] for part in SWINGS_WITH_CRANK}
        return poses

    # --------------------------------------------------------- whole engine

    def bodies(self, crank, exploded: bool = False) -> list[Body]:
        """Every solid piece in the engine. The drawn bores and deck are replaced by one block per bank."""
        crank = np.atleast_1d(np.asarray(crank, dtype=float))
        raw, n, out = self.m.spec.raw["parts"], len(crank), []
        shift = {p: self.m.explode_shift(p) if exploded else np.zeros(3) for p in raw}
        shared = self.m.poses(crank)
        for part, info in raw.items():
            if not info.get("shared"):
                continue
            turn, spot = matrices(shared[part].rotation), shared[part].position + shift[part]
            for piece in self.pieces(part):
                out.append(Body(
                    part, piece.shape, piece.shape, piece.cylinders,
                    turn @ matrices(piece.rotation), spot + turn @ piece.position, where=piece.where,
                ))
        for c in self.cylinders:
            q, move = self.frame(c)
            turn, poses = matrices(q)[0], self.local_poses(c, crank)
            for part, info in raw.items():
                if info.get("shared") or info.get("reference"):
                    continue
                pose = poses[part]
                out.append(Body(
                    part, part, shape_of(part), frozenset([c.number]),
                    turn @ matrices(pose.rotation), (pose.position + shift[part]) @ turn.T + move,
                    None if pose.morph is None else pose.morph * self.m.full_lift,
                ))
        if not exploded:
            out += [self._block(far, n) for far in (False, True)]
        return out

    def _block(self, far: bool, n: int) -> Body:
        """The shape runs rearward from the first bore, so the far bank starts from its last one."""
        still = self.m.poses(np.zeros(1))["bore"]
        first = next(c for c in self.cylinders if c.far == far and c.row == (self.rows - 1 if far else 0))
        q, move = self.frame(first)
        turn = matrices(q)[0]
        return Body(
            BLOCK, BLOCK, BLOCK, frozenset(c.number for c in self.cylinders if c.far == far),
            np.repeat(turn @ matrices(still.rotation), n, axis=0),
            np.repeat(still.position @ turn.T + move, n, axis=0),
        )


def rolled(body: Body, degrees: int) -> Body:
    """The same body running late by whole samples. For tests that need something out of time."""
    late = lambda a: None if a is None else np.roll(a, degrees, axis=0)  # noqa: E731
    return replace(body, turn=late(body.turn), spot=late(body.spot), lift=late(body.lift))
