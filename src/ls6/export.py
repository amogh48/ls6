"""Build the GLB, model index and rocker report. Run with `uv run ls6-build`."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import parts, timing
from .glb import METERS, Writer, mesh_shape
from .kinematics import Mechanism, Pose
from .layout import Engine, shape_of
from .report import rocker_report
from .spec import DATA_FILE, ROOT, Spec, load

MODELS = ROOT / "viewer" / "public" / "models"
REPORT = ROOT / "reports" / "rocker.md"
PACKER = ROOT / "scripts" / "meshopt.mjs"
CHAIN_STEPS = 8  # samples stored for each link the chain moves
CYCLE_SECONDS = 4.0  # animation length for one full cycle; the viewer maps the crank to it

# Mesh limits by shape: distance in mm, angle in radians. The lobes set their own detail.
NORMAL = (0.05, 0.30)
CAST = (0.50, 0.80)
FAIR, ROUGH = (0.10, 0.60), (0.20, 0.60)
SMOOTH = (0.30, 0.80)  # large and plain, so it takes few triangles
MESH = {"spring": FAIR, "link_inner": FAIR, "link_outer": FAIR, "head": CAST, "gasket": CAST, "block": CAST, "intake": CAST,
        "cover_driver": (0.20, 0.40), "cover_passenger": (0.20, 0.40), "cover_lettering": (0.20, 0.40),
        "balancer_ring": (0.20, 0.40), "balancer_hub": (0.10, 0.40), "flywheel": (0.20, 0.40), "starter": (0.10, 0.40),
        "cam_sprocket": (0.10, 0.40), "reluctor": ROUGH,
        "pump_inner": ROUGH, "wire": ROUGH, "coil": ROUGH, "plug": FAIR,
        "water_housing": CAST, "water_pulley": SMOOTH, "water_impeller": ROUGH, "thermostat_housing": CAST,
        "water_gasket": ROUGH, "water_bolt": ROUGH, "thermostat_bolt": ROUGH,
        **dict.fromkeys(("pump_housing", "pickup", "oil_pan", "front_cover", "rear_cover", "rear_seal", "front_seal", "valley_cover", "valve_cover", "oil_filler", "throttle_body"), FAIR)}
SIZE_LIMIT = 2_200_000  # bytes; with about 700 KB of viewer this keeps the site under 3 MB


def source_hash() -> str:
    """Fingerprint of everything that decides the GLB's contents."""
    digest = hashlib.sha256()
    files = [DATA_FILE, ROOT / "uv.lock", *sorted((ROOT / "src" / "ls6").glob("*.py")), PACKER]
    for path in files:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def crank_samples(spec: Spec) -> np.ndarray:
    return np.arange(spec.raw["cycle"]["period"] + 1, dtype=float)


def shapes_of(engine: Engine, part: str) -> list[str]:
    """The distinct shapes a part is made of."""
    if engine.m.spec.raw["parts"][part].get("shared"):
        return list(dict.fromkeys(piece.shape for piece in engine.pieces(part)))
    return [shape_of(part)]


def describe(engine: Engine, crank: np.ndarray, read: dict[str, set[str]]) -> dict:
    """Everything the viewer shows, so it needs no knowledge of the assembly.

    `read` holds the dimensions each part's shape used. Listing them all keeps a part from
    looking better sourced than it is.
    """
    m = engine.m
    spec, raw = m.spec, m.spec.raw
    values = m.channels(crank)
    glow = {n: {k: v for k, v in p.get("lights", {}).items() if v in spec.dims} for n, p in raw["parts"].items()}
    shape = {n: [k for k in spec.dims if k in read[n] | set(glow[n].values()) and k not in p["dims"]] for n, p in raw["parts"].items()}
    used = {k for n, p in raw["parts"].items() for k in [*p["dims"], *shape[n]]}
    dims = {}
    for key in used:
        d = spec.dims[key]
        value = d.value if d.unit == "text" else round(d.value, 5)
        entry = {"label": d.label, "value": value, "unit": d.unit, "confidence": d.confidence, "source": list(d.source)}
        if d.unit == "in" and d.kind in ("diameter", "radius") and d.kind not in d.label.lower():
            entry["kind"] = d.kind
        optional = {"note": d.note, "from": d.start, "to": d.end, "expr": d.expr}
        dims[key] = entry | {k: v for k, v in optional.items() if v}
        if d.alternates:
            dims[key]["alternates"] = [dict(a) for a in d.alternates]
    listed = []
    for key, p in raw["parts"].items():
        shift = m.explode_shift(key) * METERS
        listed.append({
            "id": key, "label": p["label"], "group": p["group"], "color": p["color"], "shared": p.get("shared", False),
            "shade": p.get("shade", 1), "outer": p.get("outer", ""), "explode": np.round(shift, 6).tolist(), "dims": p["dims"],
            "shape": shape[key],
        })
        if "lights" in p:
            at = parts.LIGHTS[key](m)
            listed[-1]["lights"] = p["lights"] | {k: spec[v] for k, v in glow[key].items()}
            listed[-1]["lights"] |= {"at": np.round(at * METERS, 6).tolist(), "size": round(spec[glow[key]["size"]] * METERS, 6)}
    return {
        "assembly": raw["assembly"],
        "sets": {"label": raw["assembly"]["set"], "items": [{"id": str(c.number), "shift": c.fires} for c in engine.cylinders]},
        "cycle": raw["cycle"] | {"seconds": CYCLE_SECONDS},
        "options": spec.options,
        "outer": raw["outer"],
        "parts": listed,
        "dims": dict(sorted(dims.items())),
        "confidence": raw["confidence"],
        "sources": raw["sources"],
        "channels": [c | {"values": np.round(values[c["id"]], 5).tolist()} for c in raw["channels"]],
        "sourceHash": source_hash(),
    }


def chain_path(engine: Engine) -> tuple[Pose, list[int], np.ndarray]:
    """One link's way round the loop and as far again as the chain moves in a cycle, where each link starts on it, and when.

    A cycle moves the chain an even number of links, so at the end every link is where another of
    its own kind began.
    """
    drive = engine.drive
    moves = round(drive.travel(engine.period)[0])
    along = np.arange((drive.links + moves) * CHAIN_STEPS + 1) / CHAIN_STEPS
    path = drive.link(drive.first + along, timing.plane(engine.m))
    return path, [k * CHAIN_STEPS for k in range(drive.links)], np.linspace(0, CYCLE_SECONDS, moves * CHAIN_STEPS + 1)


def build_glb(m: Mechanism) -> bytes:
    engine, crank, info = Engine(m), crank_samples(m.spec), m.spec.raw["parts"]
    uses = {part: shapes_of(engine, part) for part in info}
    made = {shape: parts.make_and_list(m, shape) for shape in dict.fromkeys(s for used in uses.values() for s in used)}
    read = {part: set().union(*(made[shape][1] for shape in used)) for part, used in uses.items()}
    writer = Writer(describe(engine, crank, read))
    writer.set_times(crank / crank[-1] * CYCLE_SECONDS)
    for shape, (solid, _) in made.items():
        mesh, morph = mesh_shape(solid, *MESH.get(shape, NORMAL)), None
        if shape == "spring":
            morph = parts.Spring(m).morph(mesh.points / METERS, m.full_lift) * METERS
        writer.add_shape(shape, mesh, morph)
    for part, p in info.items():
        writer.add_material(part, p["color"], p.get("finish", "machined"))
        if "trim" in p:
            writer.add_material(f"{part} trim", p["trim"], p.get("finish", "machined"))

    shared = engine.shared_poses(crank)
    for part in [part for part, p in info.items() if p.get("shared")]:
        pieces = [(p.shape, p.rotation, p.position, p.trim) for p in engine.pieces(part)]
        if info[part].get("turns") == "chain":
            writer.add_chain(part, pieces, *chain_path(engine))
        else:
            writer.add_part(part, pieces, shared[part])
    # Two cycles of cylinder 1's motion, forward and with the crank reversed. Every cylinder plays
    # one cycle of it, starting where the firing order puts it.
    period = engine.period
    two = np.arange(2 * period + 1) % period
    ahead, back = m.poses(two), m.poses(-two % period)
    for c in engine.cylinders:
        group = writer.add_group(f"{m.spec.raw['assembly']['set']} {c.number}", *engine.frame(c))
        for part in [part for part, p in info.items() if not p.get("shared")]:
            pose: Pose = (back if engine.reversed(part, c) else ahead)[part]
            pieces = [(shape_of(part), (0, 0, 0, 1), np.zeros(3), False)]
            writer.add_part(part, pieces, pose, (period - c.fires) % period, group, str(c.number))
    return writer.tobytes()


def compress(data: bytes, how: str = "pack") -> bytes:
    """Run the GLB through meshoptimizer, which only ships for JavaScript here. `unpack` undoes it."""
    with tempfile.TemporaryDirectory() as folder:
        before, after = Path(folder) / "in.glb", Path(folder) / "out.glb"
        before.write_bytes(data)
        subprocess.run(["node", str(PACKER), how, str(before), str(after)], check=True, cwd=ROOT)
        return after.read_bytes()


def main() -> None:
    m = Mechanism(load())
    data = compress(build_glb(m))
    if len(data) > SIZE_LIMIT:
        raise SystemExit(f"GLB is {len(data):,} bytes, over the {SIZE_LIMIT:,} limit. Nothing written.")
    MODELS.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(exist_ok=True)
    (MODELS / "ls6.glb").write_bytes(data)
    index = {"default": "ls6", "models": [{"id": "ls6", "file": "ls6.glb", "lessons": "ls6.lessons.json"}]}  # scripts/lessons.py
    (MODELS / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")
    REPORT.write_text(rocker_report(m), encoding="utf-8", newline="\n")
    print(f"viewer/public/models/ls6.glb  {len(data):,} bytes")
    print("reports/rocker.md")


if __name__ == "__main__":
    main()
