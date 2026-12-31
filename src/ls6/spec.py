"""Load data/ls6.toml, enforce the confidence rules and resolve derived values."""

from __future__ import annotations

import ast
import math
import operator
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_FILE = ROOT / "data" / "ls6.toml"

CONFIDENCE = ("published", "calculated", "estimated")
UNITS = ("in", "mm", "cc", "cu in", "lb", "deg", "ratio", "count", "text")
KINDS = ("length", "diameter", "radius", "thickness", "clearance")
# Kinds of source that cannot support a "published" value on their own.
WEAK_SOURCES = ("forum", "model")
CHECK_TOLERANCE = 6e-5  # `value` beside an `expr` is written to four decimals

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sind": lambda a: math.sin(math.radians(a)),
    "cosd": lambda a: math.cos(math.radians(a)),
}


class SpecError(ValueError):
    """The data file breaks one of its own rules."""


@dataclass(frozen=True)
class Dim:
    key: str
    label: str
    value: float | str  # a string only when the unit is "text"
    unit: str
    kind: str
    confidence: str
    source: tuple[str, ...]
    note: str = ""
    start: str = ""
    end: str = ""
    expr: str = ""
    inputs: tuple[str, ...] = ()
    alternates: tuple[dict, ...] = ()


@dataclass(frozen=True)
class Spec:
    dims: dict[str, Dim]
    options: dict[str, str]
    raw: dict = field(repr=False)

    def __getitem__(self, key: str) -> float:
        return self.dims[key].value


def _inputs(expr: str) -> tuple[str, ...]:
    tree = ast.parse(expr, mode="eval")
    keys = {
        f"{n.value.id}.{n.attr}"
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
    }
    return tuple(sorted(keys))


def _evaluate(expr: str, lookup) -> float:
    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            return lookup(f"{n.value.id}.{n.attr}")
        if isinstance(n, ast.BinOp) and type(n.op) in _BINARY:
            return _BINARY[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -walk(n.operand)
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in _FUNCTIONS
            and len(n.args) == 1
            and not n.keywords
        ):
            return _FUNCTIONS[n.func.id](walk(n.args[0]))
        raise SpecError(f"unsupported syntax in expression: {expr!r}")

    return float(walk(ast.parse(expr, mode="eval")))


def _choose(key: str, entry: dict, options: dict[str, str]) -> tuple[dict, bool]:
    """Apply [options] to an entry. Returns the entry in force and whether it is the default."""
    if "select" not in entry:
        return entry, True
    choice = options[entry["select"]]
    if choice == entry["id"]:
        return entry, True
    for alt in entry.get("alternates", ()):
        if alt.get("id") == choice:
            kept = {k: v for k, v in entry.items() if k not in ("value", "expr", "note")}
            others = [entry | {"alternates": []}] + [
                a for a in entry["alternates"] if a is not alt
            ]
            return kept | alt | {"alternates": others}, False
    raise SpecError(f"{key}: option {entry['select']!r} has no choice {choice!r}")


def resolve(raw: dict, options: dict[str, str] | None = None, check: bool = True) -> Spec:
    """Resolve every entry. `check` compares written values with their expressions."""
    opts = dict(raw["options"])
    unknown = set(options or {}) - set(opts)
    if unknown:
        raise SpecError(f"unknown options: {sorted(unknown)}")
    opts |= options or {}
    sources = raw["sources"]

    chosen = {
        f"{group}.{name}": _choose(f"{group}.{name}", entry, opts)
        for group, items in raw["dims"].items()
        for name, entry in items.items()
    }
    entries = {key: entry for key, (entry, _) in chosen.items()}
    # Values written beside an `expr` hold for the default entries, whatever [options] says.
    is_default = all(default for _, default in chosen.values())

    done: dict[str, Dim] = {}
    active: list[str] = []

    def value_of(key: str) -> float:
        return build(key).value

    def build(key: str) -> Dim:
        if key in done:
            return done[key]
        if key not in entries:
            raise SpecError(f"{active[-1] if active else '?'}: unknown input {key!r}")
        if key in active:
            raise SpecError(f"circular expression: {' -> '.join([*active, key])}")
        active.append(key)
        e = entries[key]

        unit, kind = e.get("unit", "in"), e.get("kind", "length")
        confidence = e.get("confidence")
        if not e.get("label"):
            raise SpecError(f"{key}: missing label")
        if confidence not in CONFIDENCE:
            raise SpecError(f"{key}: confidence must be one of {CONFIDENCE}")
        if unit not in UNITS or kind not in KINDS:
            raise SpecError(f"{key}: bad unit {unit!r} or kind {kind!r}")
        if unit in ("in", "mm") and kind == "length" and not (e.get("from") and e.get("to")):
            raise SpecError(f"{key}: a length must name its `from` and `to` points")
        for src in [*e.get("source", ()), *(s for a in e.get("alternates", ()) for s in a["source"])]:
            if src not in sources:
                raise SpecError(f"{key}: unknown source {src!r}")
        if not e.get("source"):
            raise SpecError(f"{key}: missing source")
        if confidence == "published" and all(
            sources[s]["kind"] in WEAK_SOURCES for s in e["source"]
        ):
            raise SpecError(f"{key}: published needs more than forum or model sources")

        expr = e.get("expr", "")
        inputs = _inputs(expr) if expr else ()
        if confidence == "calculated":
            if not inputs:
                raise SpecError(f"{key}: calculated needs an expr with inputs")
            weak = [i for i in inputs if build(i).confidence == "estimated"]
            if weak:
                confidence = "estimated"  # one guess among the inputs makes the result a guess
        if expr:
            value = _evaluate(expr, value_of)
            if check and is_default and "value" in e and abs(value - e["value"]) > CHECK_TOLERANCE:
                raise SpecError(f"{key}: file says {e['value']}, expr gives {value:.5f}")
        elif "value" in e:
            value = str(e["value"]) if unit == "text" else float(e["value"])
        else:
            raise SpecError(f"{key}: needs a value or an expr")
        if unit != "text" and not math.isfinite(value):
            raise SpecError(f"{key}: value is not finite")

        active.pop()
        done[key] = Dim(
            key, e["label"], value, unit, kind, confidence, tuple(e["source"]),
            e.get("note", ""), e.get("from", ""), e.get("to", ""), expr, inputs,
            tuple(e.get("alternates", ())),
        )
        return done[key]

    for key in entries:
        build(key)
    for part, p in raw["parts"].items():
        for key in p["dims"]:
            if key not in done:
                raise SpecError(f"part {part}: unknown dimension {key!r}")
    return Spec({k: done[k] for k in entries}, opts, raw)


def load(path: Path = DATA_FILE, options: dict[str, str] | None = None) -> Spec:
    return resolve(tomllib.loads(path.read_text(encoding="utf-8")), options)
