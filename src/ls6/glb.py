"""Turn build123d shapes into one animated GLB.

build123d's exporter supplies the triangles and exact surface normals. It writes one
primitive per CAD face plus unused texture coordinates, so the faces are merged here and
the file is written directly:

    set             one cylinder's fixed place in the engine, or nothing for a shared part
      offset        exploded-view offset, moved by the viewer
        part        crank motion, driven by the animation; holds the mesh, or several pieces

Positions are stored as 16-bit steps and normals as 8-bit ones (KHR_mesh_quantization), which takes
half the space. Each mesh's node carries the scale that turns its steps back into meters.
scripts/meshopt.mjs then compresses the finished file.
"""

from __future__ import annotations

import json
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path

import build123d as b
import numpy as np
from nanocct.BRepMesh import BRepMesh_IncrementalMesh

from .kinematics import Pose

METERS = 0.0254  # per inch
MM = 25.4  # per inch
CAD_UNIT = 0.001  # build123d writes one CAD unit as this many meters
FLOAT, BYTE, SHORT, USHORT, UINT = 5126, 5120, 5122, 5123, 5125
DTYPE = {FLOAT: "<f4", BYTE: "<i1", SHORT: "<i2", USHORT: "<u2", UINT: "<u4"}
FINISHES = {"machined": (0.55, 0.42), "cast": (0.35, 0.65), "plastic": (0.0, 0.55), "gloss": (0.0, 0.22)}  # metallic, roughness
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


@dataclass(frozen=True)
class Mesh:
    points: np.ndarray  # (n, 3) meters, in the part's own frame
    normals: np.ndarray
    triangles: np.ndarray  # (m, 3)


def split_glb(data: bytes) -> tuple[dict, bytes]:
    magic, _, _ = struct.unpack_from("<4sII", data)
    if magic != b"glTF":
        raise ValueError("not a GLB file")
    size = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20 : 20 + size]), data[28 + size :]


def read_accessor(doc: dict, blob: bytes, index: int) -> np.ndarray:
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    dtype, width = np.dtype(DTYPE[a["componentType"]]), WIDTH[a["type"]]
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = view.get("byteStride", dtype.itemsize * width)
    raw = np.frombuffer(blob, np.uint8, stride * (a["count"] - 1) + dtype.itemsize * width, start)
    rows = np.lib.stride_tricks.as_strided(raw, (a["count"], dtype.itemsize * width), (stride, 1))
    return np.ascontiguousarray(rows).view(dtype).reshape(a["count"], width)


def mesh_shape(shape: b.Shape, deflection: float, angle: float, free: tuple[float, float] | None = None) -> Mesh:
    """Tessellate a shape modeled in inches. `deflection` is in mm, the result in meters.

    Meshed here rather than by the exporter, which treats its limit as a fraction of each
    edge's size instead of a distance. The exporter then reuses this mesh and adds normals.
    Inches become meters on the finished mesh, because Shape.scale() resizes a placed face
    without moving it.

    `free` sets coarser limits for faces that are neither flat nor simply round, such as a port's.
    They take most of the triangles and never touch another part.
    """
    limit = deflection / MM
    if free:
        exact = [f for f in shape.faces() if f.geom_type in (b.GeomType.PLANE, b.GeomType.CYLINDER, b.GeomType.CONE)]
        BRepMesh_IncrementalMesh(b.Compound(exact).wrapped, limit, False, angle, False)
        deflection, angle = free
        limit = deflection / MM
    BRepMesh_IncrementalMesh(shape.wrapped, limit, False, angle, False)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "part.glb"
        if not b.export_gltf(shape, str(path), binary=True, linear_deflection=10 * limit, angular_deflection=angle):
            raise RuntimeError("build123d could not export the shape")
        doc, blob = split_glb(path.read_bytes())
    points, normals, triangles, base = [], [], [], 0
    for node, turn, move in _placed_meshes(doc):
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            p = read_accessor(doc, blob, prim["attributes"]["POSITION"]) @ turn.T + move
            p = p / CAD_UNIT * METERS
            points.append(p)
            normals.append(read_accessor(doc, blob, prim["attributes"]["NORMAL"]) @ turn.T)
            triangles.append(read_accessor(doc, blob, prim["indices"]).reshape(-1, 3).astype(np.int64) + base)
            base += len(p)
    both = np.hstack([np.vstack(points), np.vstack(normals)]).astype("<f4")
    unique, inverse = np.unique(both, axis=0, return_inverse=True)
    tri = inverse.reshape(-1)[np.vstack(triangles)]
    flat = (tri[:, 0] == tri[:, 1]) | (tri[:, 1] == tri[:, 2]) | (tri[:, 0] == tri[:, 2])
    result = Mesh(unique[:, :3], unique[:, 3:], tri[~flat])
    _check_mesh(result, shape, deflection)
    return result


def _placed_meshes(doc: dict):
    """Each mesh node with its rotation and offset in CAD axes.

    Shapes that carry a location are exported as a node transform, not baked into the mesh.
    glTF is Y-up and CAD is Z-up, so the exporter's root turn is undone here.
    """
    to_cad = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])

    def walk(index, turn, move):
        node = doc["nodes"][index]
        if "matrix" in node or not np.allclose(node.get("scale", 1), 1):
            raise ValueError("unexpected transform in build123d's export")
        x, y, z, w = node.get("rotation", (0, 0, 0, 1))
        own = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ])
        move = turn @ np.array(node.get("translation", (0, 0, 0)), float) + move
        turn = turn @ own
        if "mesh" in node:
            yield node, turn, move
        for child in node.get("children", ()):
            yield from walk(child, turn, move)

    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        yield from walk(root, to_cad, np.zeros(3))


def _check_mesh(mesh: Mesh, shape: b.Shape, deflection: float) -> None:
    """The mesh must lie on the CAD surface, in the same place, with nothing missing."""
    points = mesh.points.astype(float) / METERS
    ends = np.unique(np.r_[points.argmin(axis=0), points.argmax(axis=0)])
    off = max(shape.distance_to(b.Vertex(*map(float, points[i]))) for i in ends)
    if off > 2 * deflection / MM + 1e-4:
        raise RuntimeError(f"mesh is {off:.4f} in off its CAD shape")
    a, c, d = points[mesh.triangles].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(c - a, d - a), axis=1).sum() / 2
    if abs(area / shape.area - 1) > 0.03:
        raise RuntimeError(f"mesh area {area:.3f} does not match CAD area {shape.area:.3f}")


@dataclass(frozen=True)
class Packed:
    """A mesh in whole steps. Positions times `scale` / 32767 give meters."""

    points: np.ndarray
    normals: np.ndarray
    triangles: np.ndarray
    scale: float
    morph: np.ndarray | None = None


def pack(mesh: Mesh, morph: np.ndarray | None = None) -> Packed:
    """Steps are measured from the part's origin, so its node needs a scale but no extra offset."""
    scale = float(np.abs(mesh.points).max())
    steps = [np.round(mesh.points / scale * 32767), np.round(mesh.normals * 127)]
    if morph is not None:
        if np.abs(morph).max() > scale:
            raise ValueError("the morph moves further than the shape is wide")
        steps.append(np.round(morph / scale * 32767))
    rows, place = np.unique(np.hstack(steps).astype(int), axis=0, return_inverse=True)
    tri = place.reshape(-1)[mesh.triangles]
    # Triangles thinner than a step have closed up.
    spot = np.unique(rows[:, :3], axis=0, return_inverse=True)[1].reshape(-1)[tri]
    flat = (spot[:, 0] == spot[:, 1]) | (spot[:, 1] == spot[:, 2]) | (spot[:, 0] == spot[:, 2])
    return Packed(rows[:, :3], rows[:, 3:6], tri[~flat], scale, rows[:, 6:] if morph is not None else None)


class Writer:
    """Stores each shape and each motion once. Copies of a part point at the same bytes."""

    def __init__(self, extras: dict):
        self.blob = bytearray()
        self.doc = {
            "asset": {"version": "2.0", "generator": "ls6-build", "extras": {"explorer": extras}},
            "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"],
            "scene": 0,
            "scenes": [{"nodes": []}],
            "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [],
            "animations": [{"name": "cycle", "channels": [], "samplers": []}],
        }
        self.shapes, self.scales, self.materials = {}, {}, {}
        self._once: dict = {}

    def _add(self, kind: str, entry: dict) -> int:
        self.doc[kind].append(entry)
        return len(self.doc[kind]) - 1

    def _shared(self, key, make) -> int:
        if key not in self._once:
            self._once[key] = make()
        return self._once[key]

    def _view(self, array: np.ndarray, target=None, stride=None) -> int:
        """Where some numbers are stored. Shapes never share: the packer puts each in its own order first."""
        self.blob += b"\0" * (-len(self.blob) % 4)
        view = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": array.nbytes}
        if target:
            view["target"] = target
        if stride:
            view["byteStride"] = stride
        self.blob += array.tobytes()
        return self._add("bufferViews", view)

    def steps(self, array: np.ndarray, component: int, bounds=False) -> int:
        """Whole steps along x, y and z, padded so each vertex starts on a four-byte boundary."""
        padded = np.zeros((len(array), 4), DTYPE[component])
        padded[:, :3] = array
        out = {
            "bufferView": self._view(padded, 34962, stride=padded.strides[0]), "componentType": component,
            "normalized": True, "count": len(array), "type": "VEC3",
        }
        if bounds:
            out |= {"min": array.min(axis=0).tolist(), "max": array.max(axis=0).tolist()}
        return self._add("accessors", out)

    def accessor(self, array: np.ndarray, kind: str, component=FLOAT, target=None, bounds=False) -> int:
        array = np.ascontiguousarray(array, dtype=DTYPE[component])
        out = {
            "bufferView": self._view(array, target), "componentType": component,
            "count": array.size // WIDTH[kind], "type": kind,
        }
        if bounds:
            rows = array.reshape(-1, WIDTH[kind])
            out |= {"min": rows.min(axis=0).tolist(), "max": rows.max(axis=0).tolist()}
        return self._add("accessors", out)

    def set_times(self, seconds: np.ndarray) -> None:
        self.times = self.accessor(seconds, "SCALAR", bounds=True)
        self.samples = len(seconds)

    def add_shape(self, name: str, mesh: Mesh, morph=None) -> None:
        packed = pack(mesh, morph)
        small = len(packed.points) < 65536
        prim = {
            "attributes": {
                "POSITION": self.steps(packed.points, SHORT, bounds=True),
                "NORMAL": self.steps(packed.normals, BYTE),
            },
            "indices": self.accessor(packed.triangles, "SCALAR", USHORT if small else UINT, 34963),
        }
        if morph is not None:
            prim["targets"] = [{"POSITION": self.steps(packed.morph, SHORT, bounds=True)}]
        self.shapes[name], self.scales[name] = prim, packed.scale

    def add_material(self, name: str, color: str, finish: str) -> None:
        rgb = [_linear(int(color[i : i + 2], 16) / 255) for i in (1, 3, 5)]
        material = {
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [*rgb, 1.0],
                "metallicFactor": FINISHES[finish][0],
                "roughnessFactor": FINISHES[finish][1],
            },
        }
        self.materials[name] = self._add("materials", material)

    def _mesh(self, shape: str, material: str) -> int:
        def make():
            prim = self.shapes[shape] | {"material": self.materials[material]}
            return self._add("meshes", {"primitives": [prim]} | ({"weights": [0.0]} if "targets" in prim else {}))

        return self._shared(("mesh", shape, material), make)

    def _node(self, rotation=None, position=None, shape=None, material=None, **fields) -> int:
        """Rotation as a quaternion, position in inches. Defaults are left out."""
        if shape is not None:
            fields |= {"mesh": self._mesh(shape, material), "scale": [round(self.scales[shape], 12)] * 3}
        if rotation is not None and not np.allclose(rotation, (0, 0, 0, 1), atol=1e-12):
            fields["rotation"] = np.round(np.asarray(rotation, dtype=float), 9).tolist()
        if position is not None and np.any(position):
            fields["translation"] = np.round(np.asarray(position, dtype=float) * METERS, 9).tolist()
        return self._add("nodes", fields)

    def add_group(self, name: str, rotation, position) -> dict:
        """A fixed frame that holds one set of parts."""
        node = self.doc["nodes"][self._node(rotation, position, name=name, children=[])]
        self.doc["scenes"][0]["nodes"].append(len(self.doc["nodes"]) - 1)
        return node

    def _track(self, node: int, path: str, values: np.ndarray, kind: str, start: int, clock: tuple[int, int] | None = None) -> None:
        """Play `values` from sample `start`. Copies that run late read the same bytes further along."""
        times, samples = clock or (self.times, self.samples)
        array = np.ascontiguousarray(values, dtype="<f4").reshape(len(values), WIDTH[kind])
        if start + samples > len(array):
            raise ValueError("the motion is too short to start there")
        view = self._shared(("motion", array.tobytes()), lambda: self._view(array))
        output = self._shared(("window", view, start, samples), lambda: self._add("accessors", {
            "bufferView": view, "byteOffset": start * array.strides[0], "componentType": FLOAT,
            "count": samples, "type": kind,
        }))
        anim = self.doc["animations"][0]

        def sampler():
            anim["samplers"].append({"input": times, "interpolation": "LINEAR", "output": output})
            return len(anim["samplers"]) - 1

        anim["channels"].append({"sampler": self._shared(("sampler", output), sampler), "target": {"node": node, "path": path}})

    def add_part(self, part: str, pieces, pose: Pose, start: int = 0, group: dict | None = None, copy: str | None = None) -> None:
        """`pieces` are (shape, rotation, position, trim) in the part's own frame, which `pose` moves."""
        extras = {"part": part} | ({"set": copy} if copy else {})
        position, rotation = pose.position * METERS, _continuous(pose.rotation)
        first = {"rotation": rotation[start], "position": pose.position[start]}
        if len(pieces) == 1 and not np.any(pieces[0][2]) and np.allclose(pieces[0][1], (0, 0, 0, 1)):
            node = self._node(**first, shape=pieces[0][0], material=part, extras=extras)
        else:
            children = [self._node(q, p, shape, f"{part} trim" if trim else part) for shape, q, p, trim in pieces]
            node = self._node(**first, children=children, extras=extras)
        offset = self._node(children=[node], extras={"offset": part} | ({"set": copy} if copy else {}))
        (group["children"] if group else self.doc["scenes"][0]["nodes"]).append(offset)
        if np.ptp(position, axis=0).max() > 1e-9:
            self._track(node, "translation", position, "VEC3", start)
        if np.ptp(rotation, axis=0).max() > 1e-9:
            self._track(node, "rotation", rotation, "VEC4", start)
        if pose.morph is not None:
            self._track(node, "weights", pose.morph, "SCALAR", start)

    def add_chain(self, part: str, pieces, path: Pose, starts: list[int], seconds: np.ndarray) -> None:
        """Links that all follow one path, each from its own place on it, on a clock of their own."""
        clock = self.accessor(seconds, "SCALAR", bounds=True), len(seconds)
        position, rotation = path.position * METERS, _continuous(path.rotation)
        links = []
        for (shape, _, _, trim), start in zip(pieces, starts, strict=True):
            links.append(self._node(rotation[start], path.position[start], shape, f"{part} trim" if trim else part))
            self._track(links[-1], "translation", position, "VEC3", start, clock)
            self._track(links[-1], "rotation", rotation, "VEC4", start, clock)
        node = self._node(children=links, extras={"part": part})
        self.doc["scenes"][0]["nodes"].append(self._node(children=[node], extras={"offset": part}))

    def tobytes(self) -> bytes:
        self.blob += b"\0" * (-len(self.blob) % 4)
        self.doc["buffers"] = [{"byteLength": len(self.blob)}]
        text = json.dumps(self.doc, separators=(",", ":"), ensure_ascii=False).encode()
        text += b" " * (-len(text) % 4)
        size = 12 + 8 + len(text) + 8 + len(self.blob)
        return b"".join([
            struct.pack("<4sII", b"glTF", 2, size),
            struct.pack("<I4s", len(text), b"JSON"), text,
            struct.pack("<I4s", len(self.blob), b"BIN\0"), bytes(self.blob),
        ])


def _continuous(q: np.ndarray) -> np.ndarray:
    """Flip signs so neighboring samples never interpolate the long way around."""
    dots = np.einsum("ij,ij->i", q[1:], q[:-1])
    return q * np.r_[1.0, np.cumprod(np.where(dots < 0, -1.0, 1.0))][:, None]


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
