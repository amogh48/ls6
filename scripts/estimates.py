"""Lists every estimated dimension in README.md. Run after changing data/ls6.toml.

uv run scripts/estimates.py
"""

from pathlib import Path

from ls6.spec import load

README = Path(__file__).resolve().parents[1] / "README.md"
START, END = "<!-- estimates:start -->\n", "<!-- estimates:end -->"
NAMES = {"pin": "Wrist pin", "cam": "Camshaft", "rod": "Connecting rod",
         "crank": "Crankshaft", "head_bolt": "Head bolts", "gasket": "Head gasket", "head": "Cylinder head", "main_cap": "Main bearing caps and bolts",
         "main_bearing": "Main bearings", "cam_bearing": "Cam bearings", "spring": "Spring, retainer and locks", "rocker": "Rocker, trunnion and bolt",
         "reluctor": "24x crank sensor wheel", "chain": "Timing chain", "sprocket": "Timing sprockets", "balancer": "Harmonic balancer and crank bolt",
         "flywheel": "Flywheel and ring gear", "starter": "Starter motor", "front_seal": "Front crank seal",
         "fastener": "Small bolts", "oil_pump": "Oil pump", "pickup": "Oil pickup tube", "windage_tray": "Windage tray", "oil_pan": "Oil pan", "oil_filter": "Oil filter",
         "cam_plate": "Cam retainer plate", "chain_damper": "Timing chain damper", "front_cover": "Front cover", "rear_cover": "Rear cover", "rear_seal": "Rear crank seal",
         "valley_cover": "Valley cover", "lifter_tray": "Lifter trays", "valve_cover": "Valve covers", "oil_filler": "Oil filler", "coil_bracket": "Coil brackets",
         "coil": "Ignition coils", "plug": "Spark plugs", "wire": "Spark plug wires", "throttle": "Throttle body",
         "water_pump": "Water pump", "thermostat": "Thermostat housing"}
UNITS = {"in": " in", "mm": " mm", "cc": " cc", "cu in": " cu in", "lb": " lb", "deg": "°", "ratio": "", "count": "", "text": ""}


def table() -> str:
    spec = load()
    sources = spec.raw["sources"]
    guesses = [d for d in spec.dims.values() if d.confidence == "estimated"]
    lines, group = [f"**{len(guesses)} of the {len(spec.dims)} dimensions are estimates.**", ""], None
    for d in guesses:
        name = d.key.split(".")[0]
        if name != group:
            lines += [""] * (group is not None) + [f"**{NAMES.get(name, name.capitalize())}**", "", "| Item | Value | Basis |", "|---|---|---|"]
            group = name
        cited = [f"[{sources[s]['title']}]({sources[s]['url']})" for s in d.source if "url" in sources[s]]
        basis = [f"From {', '.join(cited)}." if cited else "Follows from other values." if d.expr else "Chosen."]
        basis += [d.note] if d.note else []
        value = d.value if d.unit == "text" else f"{round(d.value, 4):g}{UNITS[d.unit]}"
        lines.append(f"| {d.label} | {value} | {' '.join(basis)} |")
    return "\n" + "\n".join(lines) + "\n\n"  # blank lines keep GitHub from joining the table to the markers


def update(text: str) -> str:
    head, rest = text.split(START)
    return head + START + table() + END + rest.split(END)[1]


if __name__ == "__main__":
    README.write_text(update(README.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    print("README.md")
