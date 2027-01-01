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

from . import block, castings, closeout, cooling, covers, ends, oiling, timing
from .kinematics import VALVES, Mechanism, Pose, turn_z
from .spec import SpecError

HALF_TURN = np.diag([-1.0, 1.0, -1.0])
HALF_TURN_Q = (0.0, 1.0, 0.0, 0.0)
FORWARD, REARWARD = (np.array([way * np.sqrt(0.5), 0, 0, np.sqrt(0.5)]) for way in (1, -1))  # where a bolt's head points
SWINGS_WITH_CRANK = ("rod", "pin")  # lean one way or the other, depending on the crank's direction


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
    where: str = ""  # tells apart copies that serve no cylinder, starting with which main bearing it is at
    kind: str = ""  # what it does, where several shapes do the same job
    trim: bool = False  # drawn in the part's second color
    pins: frozenset[int] = frozenset()  # the chain pins it turns on


@dataclass(frozen=True)
class Body:
    """One solid piece in the engine frame, at each crank sample."""

    part: str  # name in the data file
    role: str  # what it does for its cylinder: the part's name, or the shape's for a shared part
    shape: str
    cylinders: frozenset[int]
    turn: np.ndarray  # (n, 3, 3)
    spot: np.ndarray  # (n, 3) inches
    lift: np.ndarray | None = None  # (n,) inches of spring compression
    where: str = ""
    pins: frozenset[int] = frozenset()

    @property
    def name(self) -> str:
        return ".".join([self.role, *map(str, sorted(self.cylinders)), *([self.where] if self.where else [])])


def shape_of(part: str) -> str:
    """Intake and exhaust parts share a shape, apart from the valves themselves."""
    base = part.partition("_")[0]
    return part if base == "valve" else base


def turned_round(q) -> np.ndarray:
    """A quaternion, followed by the half turn that carries one bank onto the other."""
    x, y, z, w = q
    return np.array([z, w, -x, -y], dtype=float)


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
        self.drive = timing.Drive(m)
        if direction != 1:
            raise SpecError("kinematics.py only solves a crank that turns clockwise")

    # --------------------------------------------------------- shared parts

    def pieces(self, part: str) -> list[Piece]:
        """What a shared part is made of, in its own frame. Parts named for a side are made per bank."""
        side = self.m.spec.raw["parts"][part].get("side")
        if side:
            return getattr(self, "_" + part.removesuffix(f"_{side}"))(side == "passenger")
        return getattr(self, "_" + part)()

    def shared_poses(self, crank) -> dict[str, Pose]:
        """Poses of the shared parts. Those that don't turn with the crank or cam stay put, and so does the chain as a whole."""
        moving = self.m.poses(crank)
        still = Pose(np.zeros((len(crank), 3)), np.repeat(turn_z(0), len(crank), axis=0))
        return {p: moving.get(info.get("turns"), still) for p, info in self.m.spec.raw["parts"].items() if info.get("shared")} | moving

    def _on_bank(self, far: bool, shape: str, spot=(0, 0, 0), where="") -> Piece:
        """`spot` is in the bank frame, along the crank from the bank's first bore in that frame."""
        x, y, z = spot
        turn, position = turn_z(-self.m.bank)[0], self.m.to_engine([[x, y]], z + self.m.bore_z)[0]
        if far:  # turned half round, so the shape runs forward from the rearmost bore
            turn, position = turned_round(turn), HALF_TURN @ position - [0, 0, (self.rows - 1) * self.step]
        return Piece(shape, turn, position, frozenset(c.number for c in self.cylinders if c.far == far), where)

    def _head(self, far: bool) -> list[Piece]:
        return [self._on_bank(far, "head")]

    def _gasket(self, far: bool) -> list[Piece]:
        return [self._on_bank(far, "gasket")]

    def _head_bolts(self, far: bool) -> list[Piece]:
        return [replace(self._on_bank(far, shape, spot, str(i)), kind="head_bolt") for i, (shape, spot) in enumerate(castings.bolts(self.m), 1)]

    def _block(self) -> list[Piece]:
        return [Piece("block", turn_z(0)[0], np.zeros(3))]

    def _by_side(self, far: bool, shape: str, **more) -> Piece:
        """A shape drawn for the driver side, in the engine frame, or the same one turned half round."""
        turn, spot = turn_z(0)[0], np.zeros(3)
        if far:
            turn, spot = turned_round(turn), np.array([0, 0, -(self.rows - 1) * self.step])
        return Piece(shape, turn, spot, frozenset(c.number for c in self.cylinders if c.far == far), **more)

    def _intake(self) -> list[Piece]:
        return [Piece("intake", turn_z(0)[0], np.zeros(3))]

    def _fuel_rail(self, far: bool) -> list[Piece]:
        return [self._by_side(far, "fuel_rail")]

    def _cover(self, far: bool) -> list[Piece]:
        return [self._by_side(far, f"cover_{'passenger' if far else 'driver'}", kind="cover"), self._by_side(far, "cover_lettering", trim=True)]

    def _main_caps(self) -> list[Piece]:
        return [Piece("main_cap", turn_z(0)[0], np.array([0, 0, z]), where=str(k)) for k, z in enumerate(block.mains(self.m), 1)]

    def _cap_bolts(self) -> list[Piece]:
        """Named for the main bearing they hold, like everything else here."""
        return [
            Piece(shape, turn_z(turn)[0], np.array(spot), where=f"{k}.{i}", kind="cap_stud" if shape == "cap_bolt_outer" else "cap_bolt")
            for i, (shape, spot, turn, k) in enumerate(block.cap_bolts(self.m), 1) if shape != "cap_bolt_side"
        ]

    def _side_bolts(self, far: bool) -> list[Piece]:
        return [
            Piece(shape, turn_z(turn)[0], np.array(spot), where=f"{k}.{i}", kind="side_bolt")
            for i, (shape, spot, turn, k) in enumerate(block.cap_bolts(self.m), 1) if shape == "cap_bolt_side" and (spot[0] < 0) == far
        ]

    def _main_bearings(self, turn: int, half: str) -> list[Piece]:
        return [Piece("main_bearing", turn_z(turn)[0], np.array([0, 0, z]), where=f"{k}.{half}") for k, z in enumerate(block.mains(self.m), 1)]

    def _upper_bearings(self) -> list[Piece]:
        """The half shells that sit in the block. The others sit in the caps."""
        return self._main_bearings(0, "upper")

    def _lower_bearings(self) -> list[Piece]:
        return self._main_bearings(180, "lower")

    def _cam_bearings(self) -> list[Piece]:
        spots = block.mains(self.m)
        x, y, _ = self.m.to_engine(self.m.cam_center, 0)[0]
        return [
            Piece(f"cam_bearing_{min(k, len(spots) - 1 - k) + 1}", turn_z(0)[0], np.array([x, y, z]), where=str(k + 1), kind="cam_bearing")
            for k, z in enumerate(spots)
        ]

    def _crank(self) -> list[Piece]:
        half = self.step / 2 + self.m.spec["crank.main_journal_width"] / 4
        last = -(self.rows - 1) * self.step
        serves = [frozenset(c.number for c in self.cylinders if c.row == row) for row in range(self.rows)]
        return [
            Piece(f"throw_{row + 1}", turn_z(self.throws[0] - at)[0], np.array([0, 0, -row * self.step]), serves[row], kind="throw")
            for row, at in enumerate(self.throws)
        ] + [
            Piece(f"crank_{end}", turn_z(0)[0], np.array([0, 0, z]), where=str(k), kind="crank_end")
            for end, z, k in (("front", half, 1), ("rear", last - half, self.rows + 1))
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

    # ----------------------------------------- timing drive and crank ends

    def _bolted(self, shape: str, spots, z: float, head, **more) -> list[Piece]:
        return [Piece(shape, head, np.array([x, y, z]), where=f"{more['at']}.{i}", kind=more.get("kind", "")) for i, (x, y) in enumerate(spots, 1)]

    def _on_crank(self, *shapes: str, at: int, trim: str = "") -> list[Piece]:
        """Shapes drawn where they sit on the crank, named for the main bearing nearby. Straight up is in line with the first throw."""
        return [Piece(shape, turn_z(0)[0], np.zeros(3), where=str(at), trim=shape == trim) for shape in shapes]

    def _on_throw(self, shape: str, row: int, rotation, z: float, at: str = "") -> Piece:
        return Piece(shape, rotation, np.array([0, 0, z]), frozenset(c.number for c in self.cylinders if c.row == row), at)

    def _reluctor(self) -> list[Piece]:
        last = self.rows - 1
        face = -(last + 1 / 2) * self.step + self.m.spec["crank.main_journal_width"] / 2
        return [self._on_throw("reluctor", last, turn_z(0)[0], face)]

    def _crank_sprocket(self) -> list[Piece]:
        return self._on_crank("crank_sprocket", at=1)

    def _cam_sprocket(self) -> list[Piece]:
        return self._on_crank("cam_sprocket", at=1)

    def _cam_sprocket_bolts(self) -> list[Piece]:
        return self._bolted("cam_sprocket_bolt", timing.cam_bolt_spots(self.m), timing.cam_bolt_seat(self.m), FORWARD, at=1)

    def _chain(self) -> list[Piece]:
        """Every link where it is at crank angle 0. Inner and outer ones take turns."""
        links = self.drive.links
        pose = self.drive.link(self.drive.first + np.arange(links), timing.plane(self.m))
        return [
            Piece(f"link_{'outer' if k % 2 else 'inner'}", pose.rotation[k], pose.position[k], where=str(k + 1), trim=bool(k % 2), pins=frozenset({k, (k + 1) % links}))
            for k in range(links)
        ]

    def _balancer(self) -> list[Piece]:
        return self._on_crank("balancer_hub", "balancer_rubber", "balancer_ring", at=1, trim="balancer_rubber")

    def _crank_bolt(self) -> list[Piece]:
        """It runs through the snout into the first throw, so it belongs to both."""
        return [self._on_throw("crank_bolt", 0, FORWARD, ends.bolt_face(self.m), at="1")]

    def _flywheel(self) -> list[Piece]:
        return self._on_crank("flywheel", "ring_gear", at=self.rows + 1, trim="ring_gear")

    def _flywheel_bolts(self) -> list[Piece]:
        seat = ends.flange_face(self.m) - self.m.spec["flywheel.thickness"]
        return self._bolted("flywheel_bolt", ends.flange_spots(self.m), seat, REARWARD, at=self.rows + 1)

    def _starter(self) -> list[Piece]:
        spot = np.array([*ends.starter_spot(self.m), 0])
        return [Piece(shape, turn_z(0)[0], spot, where=str(self.rows + 1), trim=shape == "pinion") for shape in ("starter", "pinion")]

    def _starter_bolts(self) -> list[Piece]:
        spot = np.array([*ends.starter_spot(self.m), 0])
        return [
            Piece(shape, turn_z(180)[0], spot + place, where=f"{self.rows + 1}.{i}", kind="starter_bolt")
            for i, (shape, place, _) in enumerate(ends.starter_bolts(self.m), 1)
        ]

    # ---------------------------------------------------------- oil system

    def _oil_pump(self) -> list[Piece]:
        return self._on_crank("pump_housing", "pump_plate", at=1)

    def _pump_inner(self) -> list[Piece]:
        return self._on_crank("pump_inner", at=1)

    def _pump_ring(self) -> list[Piece]:
        return self._on_crank("pump_ring", at=1)

    def _pump_bolts(self) -> list[Piece]:
        return self._bolted("pump_bolt", oiling.pump_bolt_spots(self.m), oiling.pump_bolt_seat(self.m), FORWARD, at=1)

    def _pickup(self) -> list[Piece]:
        return [Piece("pickup", turn_z(0)[0], np.zeros(3))]

    def _windage_tray(self) -> list[Piece]:
        return [Piece("tray", turn_z(0)[0], np.zeros(3))]

    def _tray_nuts(self) -> list[Piece]:
        """One on each outer main cap bolt, under the tray."""
        down = oiling.tray_seat(self.m) + self.m.spec["windage_tray.thickness"]
        return [
            Piece("tray_nut", turn_z(180)[0], np.array([x, -down, z]), where=f"{k}.{i}")
            for i, (shape, (x, _, z), _, k) in enumerate(block.cap_bolts(self.m), 1) if shape == "cap_bolt_outer"
        ]

    def _oil_pan(self) -> list[Piece]:
        return [Piece("oil_pan", turn_z(0)[0], np.zeros(3))]

    def _oil_pan_bolts(self) -> list[Piece]:
        return [Piece(shape, turn_z(180)[0], np.array(spot), where=where, kind="pan_bolt") for shape, spot, where in oiling.pan_bolts(self.m)]

    def _oil_filter(self) -> list[Piece]:
        return [Piece("oil_filter", turn_z(0)[0], np.array(oiling.filter_spot(self.m)))]

    # --------------------------------------- covers, ignition, throttle body

    def _fixed(self, *shapes: str, at: str = "", trim: str = "") -> list[Piece]:
        """Shapes drawn where they sit in the engine."""
        return [Piece(shape, turn_z(0)[0], np.zeros(3), where=at, trim=shape == trim) for shape in shapes]

    def _bank_bolts(self, far: bool, shape: str, spots) -> list[Piece]:
        return [self._on_bank(far, shape, spot, str(i)) for i, spot in enumerate(spots, 1)]

    def _cam_plate(self) -> list[Piece]:
        return self._fixed("cam_plate", at="1")

    def _cam_plate_bolts(self) -> list[Piece]:
        return self._bolted("cam_plate_bolt", closeout.cam_plate_spots(self.m), closeout.cam_plate_seat(self.m), FORWARD, at=1)

    def _chain_damper(self) -> list[Piece]:
        return self._fixed("chain_damper", at="1")

    def _chain_damper_bolts(self) -> list[Piece]:
        return self._bolted("chain_damper_bolt", closeout.damper_spots(self.m), closeout.damper_seat(self.m), FORWARD, at=1)

    def _front_cover(self) -> list[Piece]:
        return self._fixed("front_cover", "front_seal", at="1", trim="front_seal")

    def _front_cover_bolts(self) -> list[Piece]:
        return self._bolted("front_cover_bolt", closeout.front_cover_spots(self.m), closeout.front_cover_seat(self.m), FORWARD, at=1)

    def _rear_cover(self) -> list[Piece]:
        return self._fixed("rear_cover", "rear_seal", at=str(self.rows + 1), trim="rear_seal")

    def _rear_cover_bolts(self) -> list[Piece]:
        return self._bolted("rear_cover_bolt", closeout.rear_cover_spots(self.m), closeout.rear_cover_faces(self.m)[1], REARWARD, at=self.rows + 1)

    def _valley_cover(self) -> list[Piece]:
        return self._fixed("valley_cover")

    def _valley_cover_bolts(self) -> list[Piece]:
        seat = self.m.spec["block.valley"] + self.m.spec["valley_cover.thickness"]
        return [Piece("valley_cover_bolt", turn_z(0)[0], np.array([x, seat, z]), where=f"{1 + i // 2}.{1 + i % 2}") for i, (x, z) in enumerate(closeout.valley_spots(self.m))]

    def _in_pairs(self, far: bool, shape: str, spots) -> list[Piece]:
        """One for each two neighboring cylinders of a bank, counted from the end where its shapes begin."""
        bank = [c.number for c in self.cylinders if c.far == far][:: -1 if far else 1]
        return [replace(self._on_bank(far, shape, spot), cylinders=frozenset(bank[2 * i : 2 * i + 2])) for i, spot in enumerate(spots)]

    def _lifter_trays(self, far: bool) -> list[Piece]:
        """One for each two cylinders, drawn over a bank's first two."""
        return self._in_pairs(far, "lifter_tray", [(0, 0, z) for z in castings.rows(self.m)[::2]])

    def _lifter_tray_bolts(self, far: bool) -> list[Piece]:
        return self._in_pairs(far, "lifter_tray_bolt", closeout.tray_bolt_spots(self.m))

    def _valve_cover(self, far: bool) -> list[Piece]:
        """Alike, apart from the oil filler on the passenger side."""
        return [self._on_bank(far, "valve_cover")] + [self._by_side(far, "oil_filler", trim=True)] * far

    def _valve_cover_bolts(self, far: bool) -> list[Piece]:
        return self._bank_bolts(far, "valve_cover_bolt", castings.valve_cover_spots(self.m))

    def _coil_bracket(self, far: bool) -> list[Piece]:
        return [self._on_bank(far, "coil_bracket")]

    def _coil_bracket_bolts(self, far: bool) -> list[Piece]:
        return self._bank_bolts(far, "coil_bracket_bolt", closeout.bracket_spots(self.m))

    def _throttle_body(self) -> list[Piece]:
        return self._fixed("throttle_body", "throttle_blade", trim="throttle_blade")

    def _throttle_bolts(self) -> list[Piece]:
        return self._bolted("throttle_bolt", covers.throttle_spots(self.m), covers.throttle_seat(self.m), FORWARD, at=1)

    # ---------------------------------------------------------- water pump

    def _on_pump(self, *shapes: str, turning: bool = False, trim: str = "") -> list[Piece]:
        """Shapes drawn about the water pump's shaft. What turns with it is already moved there by its pose."""
        x, y, z = cooling.place(self.m)
        spot = np.array([0, 0, z] if turning else [x, y, z])
        return [Piece(shape, turn_z(0)[0], spot, where="1", trim=shape == trim) for shape in shapes]

    def _water_pump(self) -> list[Piece]:
        return self._on_pump("water_housing", "water_back", trim="water_back")

    def _water_impeller(self) -> list[Piece]:
        return self._on_pump("water_impeller", turning=True)

    def _water_pulley(self) -> list[Piece]:
        return self._on_pump("water_pulley", turning=True)

    def _water_gaskets(self) -> list[Piece]:
        """Alike. The passenger side's is turned half round."""
        spot = np.add(cooling.place(self.m), [0, 0, self.m.spec["water_pump.gasket"] / 2])
        turn = turn_z(0)[0]
        return [Piece("water_gasket", q, spot, where=f"1.{i}") for i, q in enumerate((turn, turned_round(turn)), 1)]

    def _thermostat_housing(self) -> list[Piece]:
        return self._on_pump("thermostat_housing")

    def _water_bolts(self) -> list[Piece]:
        x, y, z = cooling.place(self.m)
        out = []
        for shape, spots, seat in (
            ("water_bolt", cooling.bolt_spots(self.m), self.m.spec["water_pump.bolt_seat"]),
            ("thermostat_bolt", cooling.thermostat_spots(self.m), cooling.thermostat_seat(self.m)),
        ):
            out += self._bolted(shape, [(x + u, y + v) for u, v in spots], z + seat, FORWARD, at=1)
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
        """Every solid piece in the engine."""
        crank = np.atleast_1d(np.asarray(crank, dtype=float))
        raw, out = self.m.spec.raw["parts"], []
        shift = {p: self.m.explode_shift(p) if exploded else np.zeros(3) for p in raw}
        shared = self.shared_poses(crank)
        for part, info in raw.items():
            if not info.get("shared"):
                continue
            turn, spot = matrices(shared[part].rotation), shared[part].position + shift[part]
            for k, piece in enumerate(self.pieces(part)):
                if piece.pins:  # a chain link, on its own way round
                    pose = self.drive.link(self.drive.first + k + self.drive.travel(crank), piece.position[2])
                    out.append(Body(part, piece.shape, piece.shape, piece.cylinders, matrices(pose.rotation), pose.position + shift[part], where=piece.where, pins=piece.pins))
                    continue
                out.append(Body(
                    part, piece.kind or piece.shape, piece.shape, piece.cylinders,
                    turn @ matrices(piece.rotation), spot + turn @ piece.position, where=piece.where,
                ))
        for c in self.cylinders:
            q, move = self.frame(c)
            turn, poses = matrices(q)[0], self.local_poses(c, crank)
            for part, info in raw.items():
                if info.get("shared"):
                    continue
                pose = poses[part]
                out.append(Body(
                    part, part, shape_of(part), frozenset([c.number]),
                    turn @ matrices(pose.rotation), (pose.position + shift[part]) @ turn.T + move,
                    None if pose.morph is None else pose.morph * self.m.full_lift,
                ))
        return out


def rolled(body: Body, degrees: int) -> Body:
    """The same body running late by whole samples. For tests that need something out of time."""
    late = lambda a: None if a is None else np.roll(a, degrees, axis=0)  # noqa: E731
    return replace(body, turn=late(body.turn), spot=late(body.spot), lift=late(body.lift))
