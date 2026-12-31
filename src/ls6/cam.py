"""Cam lobe profile: the smoothest roller-lifter curve through the listed durations.

GM's real profile is not public. This curve minimizes jerk while passing through the
peak lift and the 0.006, 0.050 and 0.200 durations. Angles are cam degrees from the nose.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import BSpline

DEGREE = 5
KNOT_STEP = 2.5  # cam degrees


@dataclass(frozen=True)
class Lobe:
    peak: float
    half_width: float
    curve: BSpline  # lift in inches against cam degrees from the nose, 0..half_width

    @classmethod
    def fit(cls, peak: float, half_width: float, durations: dict[float, float]) -> "Lobe":
        """`durations` maps lifter lift in inches to crank degrees."""
        n = round(half_width / KNOT_STEP)
        inner = np.linspace(0, half_width, n + 1)
        knots = np.r_[[0.0] * DEGREE, inner, [half_width] * DEGREE]
        count = len(knots) - DEGREE - 1
        basis = BSpline(knots, np.eye(count), DEGREE)

        # Integral of squared third derivative, by Gauss-Legendre on each knot span.
        g, w = np.polynomial.legendre.leggauss(4)
        half = np.diff(inner) / 2
        x = ((inner[:-1] + half)[:, None] + half[:, None] * g).ravel()
        weights = (half[:, None] * w).ravel()
        jerk = basis.derivative(3)(x)
        cost = jerk.T @ (weights[:, None] * jerk)
        cost /= np.abs(cost).max()

        def row(at, order=0):
            return basis.derivative(order)(at) if order else basis(at)

        rows = [(row(0.0), peak), (row(0.0, 1), 0), (row(0.0, 3), 0)]
        rows += [(row(half_width, k), 0) for k in range(4)]
        rows += [(row(crank / 4), lift) for lift, crank in durations.items()]
        a = np.array([r for r, _ in rows])
        b = np.array([v for _, v in rows], dtype=float)
        m = len(b)
        system = np.block([[cost, a.T], [a, np.zeros((m, m))]])
        solution = np.linalg.solve(system, np.r_[np.zeros(count), b])
        lobe = cls(peak, half_width, BSpline(knots, solution[:count], DEGREE))
        lobe._check()
        return lobe

    def _check(self) -> None:
        x = np.linspace(0, self.half_width, 4001)
        if np.any(np.diff(self.curve(x)) > 1e-7) or self.curve(x).min() < -1e-7:
            raise ValueError("lobe lift is not a single smooth hump")

    def lift(self, angle, order: int = 0):
        """Lift at cam degrees from the nose. `order` gives derivatives per radian."""
        a = (np.asarray(angle, dtype=float) + 180) % 360 - 180
        r = np.abs(a)
        on = r < self.half_width
        curve = self.curve.derivative(order) if order else self.curve
        value = np.where(on, curve(np.minimum(r, self.half_width)), 0.0)
        if order % 2:
            value = value * np.sign(a)
        return value * np.degrees(1.0) ** order

    def contour(self, base_radius: float, roller_radius: float, points: int = 720):
        """Lobe surface that gives this lift to a roller. Nose at +Y, counterclockwise."""
        a = np.linspace(-180, 180, points, endpoint=False)
        rho = base_radius + roller_radius + self.lift(a)
        slope = self.lift(a, 1)
        phi = np.radians(a + 90)
        radial = np.c_[np.cos(phi), np.sin(phi)]
        around = np.c_[-np.sin(phi), np.cos(phi)]
        normal = rho[:, None] * radial - slope[:, None] * around
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        return rho[:, None] * radial - roller_radius * normal
