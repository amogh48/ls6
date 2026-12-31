"""Reads the exported GLB without using any of the package's own geometry code."""

import json
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
GLB = ROOT / "viewer" / "public" / "models" / "ls6.glb"
INCH = 0.0254
TYPES = {5126: "<f4", 5120: "<i1", 5122: "<i2", 5123: "<u2", 5125: "<u4"}
FULL = {5120: 127, 5122: 32767}  # what a normalized whole number is a share of
COUNT = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}


def rotate(q, p):
    """Rotate points p (..., k, 3) by quaternions q (..., 4), stored x, y, z, w."""
    q = np.asarray(q, float)
    u, w = q[..., None, :3], q[..., None, 3:]
    p = np.atleast_2d(p)
    return p + 2 * np.cross(u, np.cross(u, p) + w * p)


def times(a, b):
    """Quaternion for turning by b, then by a."""
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    (u, v), (s, t) = (a[..., :3], b[..., :3]), (a[..., 3:], b[..., 3:])
    return np.concatenate([s * v + t * u + np.cross(u, v), s * t - (u * v).sum(axis=-1, keepdims=True)], axis=-1)


def unpacked(path):
    """The compressed file as a plain GLB, by way of meshoptimizer's own decoder."""
    with tempfile.TemporaryDirectory() as folder:
        plain = Path(folder) / "plain.glb"
        subprocess.run(["node", str(ROOT / "scripts" / "meshopt.mjs"), "unpack", str(path), str(plain)], check=True, cwd=ROOT)
        return plain.read_bytes()


class Model:
    """Parts are named with the cylinder they belong to, "1" unless told otherwise.

    The crank and cam serve every cylinder, so for them the cylinder makes no difference.
    """

    def __init__(self, path):
        data = unpacked(path)
        size = struct.unpack_from("<I", data, 12)[0]
        self.doc = json.loads(data[20 : 20 + size])
        self.blob = data[28 + size :]
        self.info = self.doc["asset"]["extras"]["explorer"]
        self.nodes, self.parent = {}, {}
        for i, n in enumerate(self.doc["nodes"]):
            if "part" in n.get("extras", {}):
                key = n["extras"]["part"], n["extras"].get("set")
                assert key not in self.nodes, key
                self.nodes[key] = i
            self.parent |= {child: i for child in n.get("children", ())}
        self.tracks = {}
        anim = self.doc["animations"][0]
        for ch in anim["channels"]:
            sampler = anim["samplers"][ch["sampler"]]
            self.tracks[ch["target"]["node"], ch["target"]["path"]] = self.read(sampler["output"])
        self.times = self.read(anim["samplers"][0]["input"]).ravel()
        self._motion = {}

    def read(self, index):
        a = self.doc["accessors"][index]
        v = self.doc["bufferViews"][a["bufferView"]]
        n, dtype = COUNT[a["type"]], np.dtype(TYPES[a["componentType"]])
        start, stride = v["byteOffset"] + a.get("byteOffset", 0), v.get("byteStride", n * dtype.itemsize)
        assert start % 4 == stride % 4 == 0 or "byteStride" not in v
        assert start + (a["count"] - 1) * stride + n * dtype.itemsize <= v["byteOffset"] + v["byteLength"]
        rows = np.ndarray((a["count"], n), dtype, self.blob, start, (stride, dtype.itemsize))
        return np.maximum(rows / FULL[a["componentType"]], -1) if a.get("normalized") else rows

    def node(self, part, cylinder="1"):
        return self.nodes[(part, None) if (part, None) in self.nodes else (part, cylinder)]

    def pieces(self, part, cylinder="1"):
        """(node, quaternion, position in inches) of everything drawn for a part."""
        i = self.node(part, cylinder)
        if "mesh" in self.doc["nodes"][i]:
            return [(i, (0, 0, 0, 1), np.zeros(3))]
        found = [(k, self.doc["nodes"][k]) for k in self.doc["nodes"][i]["children"]]
        return [(k, n.get("rotation", (0, 0, 0, 1)), np.array(n.get("translation", (0, 0, 0))) / INCH) for k, n in found]

    def mesh_of(self, node):
        return self.doc["nodes"][node]["mesh"]

    def mesh_points(self, node, target=None):
        """Vertices drawn by a node, in inches, or how far a morph target moves them."""
        prim = self.doc["meshes"][self.mesh_of(node)]["primitives"][0]
        index = (prim["attributes"] if target is None else prim["targets"][target])["POSITION"]
        return self.read(index).astype(float) * self.doc["nodes"][node].get("scale", (1, 1, 1)) / INCH

    def points(self, part, cylinder="1"):
        """Mesh points in inches, in the part's own frame."""
        return np.vstack([rotate(q, self.mesh_points(node)) + t for node, q, t in self.pieces(part, cylinder)])

    def motion(self, part, cylinder="1"):
        """Position in inches and quaternion in the engine frame, at every whole degree."""
        node = self.node(part, cylinder)
        if node not in self._motion:
            fixed = self.doc["nodes"][node]
            at = lambda path, still: self.tracks.get((node, path), np.tile(fixed.get(path, still), (len(self.times), 1))).astype(float)  # noqa: E731
            t, q, above = at("translation", (0, 0, 0)), at("rotation", (0, 0, 0, 1)), self.parent.get(node)
            while above is not None:
                n = self.doc["nodes"][above]
                turn = n.get("rotation", (0, 0, 0, 1))
                t, q = rotate(turn, t) + n.get("translation", (0, 0, 0)), times(turn, q)
                above = self.parent.get(above)
            self._motion[node] = t / INCH, q
        return self._motion[node]

    def pose(self, part, crank, cylinder="1"):
        """The same at one whole crank degree, or a slice of them."""
        t, q = self.motion(part, cylinder)
        return t[crank], q[crank]

    def placed(self, part, crank, points, cylinder="1"):
        t, q = self.pose(part, crank, cylinder)
        return rotate(q, points) + t[..., None, :]


def pytest_collection_modifyitems(items):
    """Space the long tests evenly, so parallel workers start with one each."""
    long = [i for i in items if i.get_closest_marker("long")]
    short = [i for i in items if not i.get_closest_marker("long")]
    size = -(-len(short) // max(len(long), 1))
    items[:] = [i for k in range(max(len(long), 1)) for i in long[k : k + 1] + short[k * size : (k + 1) * size]]


@pytest.fixture(scope="session")
def model():
    return Model(GLB)


@pytest.fixture(scope="session")
def mech():
    from ls6 import kinematics, spec

    return kinematics.Mechanism(spec.load())
