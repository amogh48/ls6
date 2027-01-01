"""Crank angle to the pose of every part of cylinder 1. layout.py places the other cylinders.

Frames, in inches:
  engine  origin on the crank axis at throw 1's center. +Y up, +Z toward the front of the
          engine, +X toward the driver side. Seen from the front, the crank turns clockwise.
  bank    engine turned about Z so +Y runs up the bore and +X points outboard. Parts are
          modeled in this orientation.

Crank angle 0 is cylinder 1 at top dead center, starting the power stroke. The linkage uses
ball centers at both pushrod ends and the tip pad's center of curvature at the valve end.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from . import spec as spec_module
from .cam import Lobe
from .spec import Spec

VALVES = ("intake", "exhaust")


def turn_z(degrees) -> np.ndarray:
    """Quaternion (x, y, z, w) for a turn about Z."""
    half = np.radians(np.atleast_1d(np.asarray(degrees, dtype=float))) / 2
    zero = np.zeros_like(half)
    return np.c_[zero, zero, np.sin(half), np.cos(half)]


def turn_y_to(direction: np.ndarray) -> np.ndarray:
    """Shortest quaternion taking +Y to each unit direction."""
    x, y, z = direction.T
    q = np.c_[z, np.zeros_like(x), -x, 1 + y]
    return q / np.linalg.norm(q, axis=1, keepdims=True)


@dataclass(frozen=True)
class Pose:
    position: np.ndarray  # (n, 3) inches, engine frame
    rotation: np.ndarray  # (n, 4) quaternion x, y, z, w
    morph: np.ndarray | None = None  # (n,) share of the larger valve lift: 0 = closed


class Mechanism:
    def __init__(self, spec: Spec):
        self.spec = s = spec
        self.bank = s["block.bank_angle"]
        self.bore_z = s["block.bank_offset"] / 2  # bank 1 sits forward of the throw center
        self.crank_radius = s["crank.stroke"] / 2
        self.roller_radius = s["lifter.roller"] / 2
        self.lobes = {
            v: Lobe.fit(
                s[f"cam.{v}_lobe_lift"],
                s["cam.ramp_half_angle"],
                {0.006: s[f"cam.{v}_duration_006"], 0.050: s[f"cam.{v}_duration_050"],
                 0.200: s[f"cam.{v}_duration_200"]},
            )
            for v in VALVES
        }
        # Crank angle at full lift. Overlap top center is at 360.
        self.peak_at = {
            "intake": 360 + s["cam.intake_centerline"],
            "exhaust": 360 - s["cam.exhaust_centerline"],
        }
        side = {"intake": 1, "exhaust": -1}  # intake sits toward the front
        across = {"intake": s["valve.intake_forward"], "exhaust": s["valve.exhaust_rearward"]}
        self.valve_z = {v: self.bore_z + side[v] * across[v] for v in VALVES}
        self.lifter_z = {
            v: self.valve_z[v] - side[v] * s["lifter.plane_offset"] for v in VALVES
        }
        self.stem = np.array([-_sin(s["valve.angle"]), _cos(s["valve.angle"])])
        deck = s["block.deck_height"]
        self.cam_center = s["cam.cam_to_crank"] * np.array([-_sin(self.bank), _cos(self.bank)])
        self.pump_center = s["oil_pump.offset"] * np.array([_cos(s["oil_pump.offset_angle"]), _sin(s["oil_pump.offset_angle"])])
        # In the bank frame: where a plug seats and which way it points, and the middle of the bracket under its coil.
        lean = s["head.plug_angle"]
        self.plug_way = np.array([_cos(lean), _sin(lean)])
        self.plug_seat = np.array([s["head.plug_x"], deck + s["head.plug_height"]]) + s["head.plug_reach"] * self.plug_way
        top = deck + s["gasket.thickness"] + s["head.height"] + s["valve_cover.inside_height"] + s["valve_cover.wall"]
        self.coil_seat = np.array([-s["coil_bracket.bolt_x"], top + s["coil_bracket.thickness"]])
        self.wire_pull = lean / 2  # degrees above the bank's own X: halfway between the ways its two ends pull off
        self.pivot = np.array([-s["rocker.pivot_inboard"], deck + s["rocker.pivot_above_deck"]])
        self.pad = np.array([-s["rocker.pad_inboard"], deck + s["rocker.pad_above_deck"]])
        self.valve_face = {
            v: np.array([-s[f"valve.{v}_face_inboard"], deck + s[f"valve.{v}_face_above_deck"]])
            for v in VALVES
        }
        self._closed_angle = self._ball_angle(np.zeros(1))[0]
        self.full_lift = max(float(self.valve_lift(self.lobes[v].peak)[0]) for v in VALVES)

    # ---------------------------------------------------------------- frames

    def to_engine(self, xy: np.ndarray, z: float) -> np.ndarray:
        """Bank-frame points to engine frame."""
        xy = np.atleast_2d(xy)
        c, s = _cos(self.bank), _sin(self.bank)
        x = c * xy[:, 0] + s * xy[:, 1]
        y = -s * xy[:, 0] + c * xy[:, 1]
        return np.c_[x, y, np.full(len(xy), z)]

    # --------------------------------------------------------------- linkage

    def explode_shift(self, part: str) -> np.ndarray:
        """How far a part moves at full explode, engine frame, as seen from cylinder 1."""
        info = self.spec.raw["parts"][part]
        if info.get("shared") and not info.get("side"):
            up, outward, forward = info.get("explode", (0, 0, 0))
            return np.array([outward, up, forward], dtype=float)
        along, inboard, forward = info.get("explode", (0, 0, 0))
        shift = self.to_engine([[-inboard, along]], forward)[0]
        return shift * (-1, 1, -1) if info.get("side") == "passenger" else shift

    def lower_ball(self, lobe_lift) -> np.ndarray:
        lift = np.atleast_1d(np.asarray(lobe_lift, dtype=float))
        rest = self.spec["cam.base_radius"] + self.spec["lifter.seat_height"]
        return np.c_[np.full(len(lift), self.cam_center[0]), self.cam_center[1] + rest + lift]

    def upper_ball(self, lobe_lift) -> np.ndarray:
        """Where the pushrod's reach meets the rocker arm's arc, on the inboard side."""
        ball = self.lower_ball(lobe_lift)
        reach = np.sqrt(
            self.spec["pushrod.center_distance"] ** 2 - self.spec["lifter.plane_offset"] ** 2
        )
        arm = self.spec["rocker.pushrod_arm"]
        gap = ball - self.pivot
        dist = np.linalg.norm(gap, axis=1)
        along = (arm**2 - reach**2 + dist**2) / (2 * dist)
        height2 = arm**2 - along**2
        if np.any(height2 <= 0):
            raise ValueError("the pushrod cannot reach the rocker")
        unit = gap / dist[:, None]
        # Turn the pivot-to-ball direction so the solution lies inboard (-X).
        side = np.c_[unit[:, 1], -unit[:, 0]]
        side *= np.where(side[:, :1] < 0, 1, -1)
        return self.pivot + along[:, None] * unit + np.sqrt(height2)[:, None] * side

    def _ball_angle(self, lobe_lift) -> np.ndarray:
        d = self.upper_ball(lobe_lift) - self.pivot
        return np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 360

    def rocker_turn(self, lobe_lift) -> np.ndarray:
        """Rocker rotation from closed, degrees about Z. Opening the valve is negative."""
        return self._ball_angle(lobe_lift) - self._closed_angle

    def valve_lift(self, lobe_lift) -> np.ndarray:
        """The flat stem tip follows the pad's center of curvature along the stem."""
        a = np.radians(self.rocker_turn(lobe_lift))
        arm = self.pad - self.pivot
        moved = np.c_[
            np.cos(a) * arm[0] - np.sin(a) * arm[1], np.sin(a) * arm[0] + np.cos(a) * arm[1]
        ]
        return -((moved - arm) @ self.stem)

    def ratio(self, lobe_lift, step: float = 1e-4) -> np.ndarray:
        """Valve travel per unit of lobe lift, at that lift."""
        x = np.atleast_1d(np.asarray(lobe_lift, dtype=float))
        return (self.valve_lift(x + step) - self.valve_lift(x - step)) / (2 * step)

    # ---------------------------------------------------------------- motion

    def pump_ring_turn(self, crank) -> np.ndarray:
        """The oil pump's outer ring, turned round its own center by an inner gear with one tooth fewer."""
        s = self.spec
        seen = s["oil_pump.offset_angle"] + self.bank + np.asarray(crank, dtype=float)  # its center, from the inner gear
        return (seen - 180) / s["oil_pump.outer_teeth"] - self.bank - crank

    def lobe_lift(self, valve: str, crank) -> np.ndarray:
        return self.lobes[valve].lift((np.asarray(crank, dtype=float) - self.peak_at[valve]) / 2)

    def pin_height(self, crank) -> np.ndarray:
        """Wrist pin center above the crank axis, along the bore."""
        a = np.radians(crank)
        r, rod = self.crank_radius, self.spec["rod.length"]
        return r * np.cos(a) + np.sqrt(rod**2 - (r * np.sin(a)) ** 2)

    def poses(self, crank) -> dict[str, Pose]:
        crank = np.atleast_1d(np.asarray(crank, dtype=float))
        n = len(crank)
        s = self.spec
        fixed = lambda deg: np.repeat(turn_z(deg), n, axis=0)  # noqa: E731
        a = np.radians(crank)

        throw = self.crank_radius * np.c_[np.sin(a), np.cos(a)]  # clockwise, bank frame
        pin = np.c_[np.zeros(n), self.pin_height(crank)]
        lean = np.degrees(np.arctan2(throw[:, 0], pin[:, 1] - throw[:, 1]))
        pin_engine = self.to_engine(pin, self.bore_z)
        out = {
            "crank": Pose(np.zeros((n, 3)), turn_z(-self.bank - crank)),
            "rod": Pose(self.to_engine(throw, self.bore_z), turn_z(-self.bank + lean)),
            "pin": Pose(pin_engine, turn_z(-self.bank + lean)),
            "piston": Pose(pin_engine, fixed(-self.bank)),
            "rings": Pose(pin_engine, fixed(-self.bank)),
            "cam": Pose(
                np.repeat(self.to_engine(self.cam_center, 0.0), n, axis=0),
                turn_z(-self.bank - crank / 2),
            ),
            "pump_ring": Pose(np.repeat([[*self.pump_center, 0.0]], n, axis=0), turn_z(self.pump_ring_turn(crank))),
            "water_impeller": Pose(np.repeat([[0.0, s["water_pump.height"], 0.0]], n, axis=0), turn_z(s["water_pump.ratio"] * crank)),  # opposite to the crank
        }
        plug_z = self.bore_z + s["head.plug_z"]
        for part, spot, turn in (("plug", self.plug_seat, s["head.plug_angle"] - 90), ("coil", self.coil_seat, 0), ("wire", self.plug_seat, self.wire_pull - 90)):
            out[part] = Pose(np.repeat(self.to_engine(spot, plug_z), n, axis=0), fixed(turn - self.bank))
        for v in VALVES:
            lobe = self.lobe_lift(v, crank)
            lift = self.valve_lift(lobe)
            low = self.to_engine(self.lower_ball(lobe), self.lifter_z[v])
            high = self.to_engine(self.upper_ball(lobe), self.valve_z[v])
            reach = high - low
            reach /= np.linalg.norm(reach, axis=1, keepdims=True)
            face = self.valve_face[v] - lift[:, None] * self.stem
            tilt = -self.bank + s["valve.angle"]
            seat = self.valve_face[v] + self.stem * self.spring_seat(v)
            tip = face + self.stem * s[f"valve.{v}_length"]
            out |= {
                f"lifter_{v}": Pose(low, fixed(-self.bank)),
                f"pushrod_{v}": Pose(low, turn_y_to(reach)),
                f"rocker_{v}": Pose(
                    np.repeat(self.to_engine(self.pivot, self.valve_z[v]), n, axis=0),
                    turn_z(-self.bank + self.rocker_turn(lobe)),
                ),
                f"trunnion_{v}": Pose(
                    np.repeat(self.to_engine(self.pivot, self.valve_z[v]), n, axis=0), fixed(tilt)
                ),
                f"valve_{v}": Pose(self.to_engine(face, self.valve_z[v]), fixed(tilt)),
                f"retainer_{v}": Pose(self.to_engine(tip, self.valve_z[v]), fixed(tilt)),
                f"spring_{v}": Pose(
                    np.repeat(self.to_engine(seat, self.valve_z[v]), n, axis=0),
                    fixed(tilt),
                    np.clip(lift / self.full_lift, 0, 1),
                ),
            }
        return out

    def spring_seat(self, valve: str) -> float:
        """Spring seat above the closed valve face, along the stem."""
        s = self.spec
        return s[f"valve.{valve}_length"] - s["spring.tip_to_retainer"] - s["spring.installed_height"]

    def channels(self, crank) -> dict[str, np.ndarray]:
        crank = np.atleast_1d(np.asarray(crank, dtype=float))
        s = self.spec
        lobe = {v: self.lobe_lift(v, crank) for v in VALVES}
        return {
            "piston_from_deck": self.pin_height(crank)
            + s["piston.compression_height"]
            - s["block.deck_height"],
            "intake_lift": self.valve_lift(lobe["intake"]),
            "exhaust_lift": self.valve_lift(lobe["exhaust"]),
            "cam_angle": crank / 2,
            "intake_rise": lobe["intake"],
            "rocker_ratio": self.ratio(lobe["intake"]),
        }


def _sin(degrees: float) -> float:
    return float(np.sin(np.radians(degrees)))


def _cos(degrees: float) -> float:
    return float(np.cos(np.radians(degrees)))


def solve_pushrod_arm(raw: dict) -> float:
    """The pushrod-side arm that gives the design lift at the published ratio."""

    def miss(arm: float) -> float:
        trial = copy.deepcopy(raw)
        trial["dims"]["rocker"]["pushrod_arm"]["value"] = arm
        m = Mechanism(spec_module.resolve(trial, check=False))
        design = m.spec["rocker.design_lift"]
        return float(m.valve_lift(design / m.spec["rocker.ratio"])[0]) - design

    return brentq(miss, 0.90, 0.98, xtol=1e-7)
