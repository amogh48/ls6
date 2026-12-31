"""Build the GLB, model index and rocker report. Run with `uv run ls6-build`."""

from __future__ import annotations

import hashlib
import json

import numpy as np

from . import parts
from .glb import METERS, Writer, mesh_shape
from .kinematics import VALVES, Mechanism
from .report import rocker_report
from .spec import DATA_FILE, ROOT, Spec, load

MODELS = ROOT / "viewer" / "public" / "models"
REPORT = ROOT / "reports" / "rocker.md"
CYCLE_SECONDS = 4.0  # animation length for one full cycle; the viewer maps the crank to it

# Mesh limits: distance in mm, angle in radians. The lobes set their own detail.
NORMAL = (0.05, 0.30)
MESH = {"bore": (0.02, 0.10), "spring_intake": (0.10, 0.60), "spring_exhaust": (0.10, 0.60)}
SIZE_LIMIT = 2_200_000  # bytes; with about 700 KB of viewer this keeps the site under 3 MB


def source_hash() -> str:
    """Fingerprint of everything that decides the GLB's contents."""
    digest = hashlib.sha256()
    files = [DATA_FILE, ROOT / "uv.lock", *sorted((ROOT / "src" / "ls6").glob("*.py"))]
    for path in files:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def crank_samples(spec: Spec) -> np.ndarray:
    return np.arange(spec.raw["cycle"]["period"] + 1, dtype=float)


def describe(m: Mechanism, crank: np.ndarray, read: dict[str, set[str]]) -> dict:
    """Everything the viewer shows, so it needs no knowledge of the assembly.

    `read` holds the dimensions each part's shape used. Listing them all keeps a part from
    looking better sourced than it is.
    """
    spec, raw = m.spec, m.spec.raw
    values = m.channels(crank)
    shape = {n: [k for k in spec.dims if k in read[n] and k not in p["dims"]] for n, p in raw["parts"].items()}
    used = {k for n, p in raw["parts"].items() for k in [*p["dims"], *shape[n]]}
    dims = {}
    for key in used:
        d = spec.dims[key]
        entry = {"label": d.label, "value": round(d.value, 5), "unit": d.unit, "confidence": d.confidence, "source": list(d.source)}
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
            "id": key, "label": p["label"], "group": p["group"], "color": p["color"],
            "reference": p.get("reference", False), "explode": np.round(shift, 6).tolist(), "dims": p["dims"],
            "shape": shape[key],
        })
    return {
        "assembly": raw["assembly"],
        "cycle": raw["cycle"] | {"seconds": CYCLE_SECONDS},
        "options": spec.options,
        "parts": listed,
        "dims": dict(sorted(dims.items())),
        "confidence": raw["confidence"],
        "sources": raw["sources"],
        "channels": [c | {"values": np.round(values[c["id"]], 5).tolist()} for c in raw["channels"]],
        "sourceHash": source_hash(),
    }


def build_glb(m: Mechanism) -> bytes:
    crank = crank_samples(m.spec)
    poses = m.poses(crank)
    made = {name: parts.make_and_list(m, name) for name in m.spec.raw["parts"]}
    writer = Writer(describe(m, crank, {name: read for name, (_, read) in made.items()}))
    writer.set_times(crank / crank[-1] * CYCLE_SECONDS)
    for name, info in m.spec.raw["parts"].items():
        mesh = mesh_shape(made[name][0], *MESH.get(name, NORMAL))
        morph = None
        if name.startswith("spring_"):
            valve = name.removeprefix("spring_")
            assert valve in VALVES
            lift = float(m.valve_lift(m.lobes[valve].peak)[0])
            morph = parts.Spring(m).morph(mesh.points / METERS, lift) * METERS
        writer.add_part(name, mesh, poses[name], info["color"], info.get("reference", False), morph)
    return writer.tobytes()


def main() -> None:
    m = Mechanism(load())
    data = build_glb(m)
    if len(data) > SIZE_LIMIT:
        raise SystemExit(f"GLB is {len(data):,} bytes, over the {SIZE_LIMIT:,} limit. Nothing written.")
    MODELS.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(exist_ok=True)
    (MODELS / "ls6.glb").write_bytes(data)
    index = {"default": "ls6", "models": [{"id": "ls6", "file": "ls6.glb"}]}
    (MODELS / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")
    REPORT.write_text(rocker_report(m), encoding="utf-8", newline="\n")
    print(f"viewer/public/models/ls6.glb  {len(data):,} bytes")
    print("reports/rocker.md")


if __name__ == "__main__":
    main()
