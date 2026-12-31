"""Reads the exported GLB without using any of the package's own geometry code."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
GLB = ROOT / "viewer" / "public" / "models" / "ls6.glb"
INCH = 0.0254
TYPES = {5126: "<f4", 5123: "<u2", 5125: "<u4"}
COUNT = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}


def rotate(q, p):
    """Rotate points p (k, 3) by one quaternion q (x, y, z, w)."""
    u, w = np.asarray(q[:3], float), float(q[3])
    p = np.atleast_2d(p)
    return p + 2 * np.cross(u, np.cross(u, p) + w * p)


class Model:
    def __init__(self, path):
        data = Path(path).read_bytes()
        size = struct.unpack_from("<I", data, 12)[0]
        self.doc = json.loads(data[20 : 20 + size])
        self.blob = data[28 + size :]
        self.info = self.doc["asset"]["extras"]["explorer"]
        self.nodes = {n["extras"]["part"]: i for i, n in enumerate(self.doc["nodes"]) if "part" in n.get("extras", {})}
        self.tracks = {}
        anim = self.doc["animations"][0]
        for ch in anim["channels"]:
            sampler = anim["samplers"][ch["sampler"]]
            self.tracks[ch["target"]["node"], ch["target"]["path"]] = self.read(sampler["output"])
        self.times = self.read(anim["samplers"][0]["input"]).ravel()

    def read(self, index):
        a = self.doc["accessors"][index]
        v = self.doc["bufferViews"][a["bufferView"]]
        n = COUNT[a["type"]]
        return np.frombuffer(self.blob, TYPES[a["componentType"]], a["count"] * n, v["byteOffset"]).reshape(-1, n)

    def points(self, part):
        """Mesh points in inches, in the part's own frame."""
        prim = self.doc["meshes"][self.doc["nodes"][self.nodes[part]]["mesh"]]["primitives"][0]
        return self.read(prim["attributes"]["POSITION"]).astype(float) / INCH

    def pose(self, part, crank):
        """Position in inches and quaternion at a whole crank degree."""
        node = self.nodes[part]
        fixed = self.doc["nodes"][node]
        at = lambda path, still: self.tracks[node, path][crank] if (node, path) in self.tracks else fixed[still]  # noqa: E731
        return np.array(at("translation", "translation"), float) / INCH, np.array(at("rotation", "rotation"), float)

    def placed(self, part, crank, points):
        t, q = self.pose(part, crank)
        return rotate(q, points) + t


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
