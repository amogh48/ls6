"""Building blocks for the shapes: cylinders, boxes, turned and extruded outlines. Inches and degrees."""

from __future__ import annotations

import math
from typing import NamedTuple

import build123d as b


def rod_z(radius: float, length: float, x=0.0, y=0.0, z=0.0) -> b.Part:
    """Cylinder along the crank axis, centered on (x, y, z)."""
    return b.Pos(x, y, z) * b.Cylinder(radius, length)


def rod_y(radius: float, y0: float, y1: float) -> b.Part:
    """Cylinder along +Y from y0 to y1."""
    return b.Pos(0, (y0 + y1) / 2, 0) * b.Rot(90, 0, 0) * b.Cylinder(radius, y1 - y0)


def box(x0, x1, y0, y1, depth, z=0.0) -> b.Part:
    return b.Pos((x0 + x1) / 2, (y0 + y1) / 2, z) * b.Box(x1 - x0, y1 - y0, depth)


class Arc(NamedTuple):
    """True circular arc, angles in degrees."""

    center: tuple[float, float]
    radius: float
    start: float
    end: float

    def at(self, share: float) -> b.Vector:
        a = math.radians(self.start + share * (self.end - self.start))
        x, y = self.center
        return b.Vector(x + self.radius * math.cos(a), y + self.radius * math.sin(a), 0)


def outline(pieces) -> b.Face:
    """Points and arcs, joined by straight lines into a flat face."""
    edges, ends = [], []
    for piece in pieces:
        if isinstance(piece, Arc):
            edges.append(b.Edge.make_three_point_arc(piece.at(0), piece.at(0.5), piece.at(1)))
            ends.append((piece.at(0), piece.at(1)))
        else:
            ends.append((b.Vector(*map(float, piece), 0),) * 2)
    for (_, here), (there, _) in zip(ends, ends[1:] + ends[:1]):
        if (there - here).length > 1e-7:
            edges.append(b.Edge.make_line(here, there))
    return b.Face(b.Wire.combine(edges)[0])


def prism(pieces, depth: float, z=0.0) -> b.Part:
    """Outline of points and arcs, joined by straight lines, extruded along the crank axis."""
    return b.Pos(0, 0, z - depth / 2) * b.extrude(outline(pieces), depth, dir=(0, 0, 1))


def ball_y(radius: float) -> b.Part:
    """Sphere with its poles on Y. A pole on a socket's edge makes an invalid solid."""
    return b.Rot(90, 0, 0) * b.Sphere(radius)


def turned(pieces) -> b.Part:
    """(radius, height) outline revolved about +Y."""
    return b.revolve(outline(pieces), b.Axis.Y)


def hex_y(corners: float, y0: float, y1: float) -> b.Part:
    """Hexagon bolt head along +Y, sized across its corners."""
    flat = b.extrude(b.RegularPolygon(corners / 2, 6), y1 - y0)
    return b.Pos(0, y1, 0) * b.Rot(90, 0, 0) * flat
