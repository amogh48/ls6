"""Checks the lessons in data/lessons and the notes in data/notes.toml against the exported model,
then packs them for the viewer.

uv run scripts/lessons.py

A lesson can only name parts, cylinders and readouts the model has. Numbers from the model are
filled in here, never typed, and everything a step lists under `facts` has to be true.
Run it after changing a lesson or a note, and after `ls6-build`.
"""

import json
import re
import struct
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "data" / "lessons"
MODELS = ROOT / "viewer" / "public" / "models"
NOTES = ROOT / "data" / "notes.toml"
OUT = MODELS / "ls6.lessons.json"
INDEX = MODELS / "index.json"  # says which parts have a note, so the viewer needn't fetch them to know
SIZE_LIMIT = 120_000  # bytes; the viewer fetches them only when someone opens the lessons
WORDS = 60  # in one step's text, so a step fits beside the engine without scrolling
LINE = 32  # words in one line of a note
OPEN = 0.01  # inches of lift. Less than this looks shut.

LESSON = {"id", "order", "title", "about", "phase", "views", "column", "fill", "groups", "step"}
STEP = {
    "id", "title", "text", "at", "sets", "parts", "lit", "outer", "view", "beside", "apart", "labels", "marks", "compare", "chart",
    "ask", "turn", "flip", "next", "pairs", "names", "deeper", "source", "facts", "column", "fill", "layers", "places",
    "lines", "slice",
}
NEEDED = {"id", "title", "text", "at", "sets", "parts", "view"}
ASK = {"hint", "hidden", "settles", "found", "choices", "after"}
AFTER = {"lit", "compare", "labels", "view", "column", "fill", "parts"}
TURN = {"by", "seconds", "say", "then", "auto", "times", "again"}  # `times` over, with a `then` for each and `again` on the button
LAYER = {"say", "then", "sets", "parts", "lit", "outer", "view", "labels", "fill"}  # each press of its button changes this much of the scene
PLACES = {"say", "seconds", "items", "then"}  # crank angles to find, by hand or with the button
SLICE = {"part", "along", "around", "wide"}  # how much of a part to show: as wide as a dimension, centered on another part
COLUMN = {"part", "along", "reads", "wide", "travel", "ratio", "label", "say", "note"}  # a block of gas to draw over a piston
FILL = {"part", "around", "along", "toward", "reach", "colors", "label", "off", "say", "note"}  # a flat ring in two colors, seen between two parts
NEXT = {"say", "seconds", "hidden", "then"}
PAIRS = {"rows", "then"}
MARK = {"part", "face", "along", "from", "to", "wide"}
VIEWS = {"together", "apart", "note"}
FILLED = re.compile(r"\{(\w+) (\w+)@(\d+)\}")
SIZE = re.compile(r"\{(\w+\.\w+)\}")
INCH = 0.0254  # meters, which the GLB is in


def explorer_info(path: Path = MODELS / "ls6.glb") -> dict:
    """The data the viewer reads, from the start of the GLB. Only the shapes after it are compressed."""
    data = path.read_bytes()
    return json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])["asset"]["extras"]["explorer"]


class Checker:
    def __init__(self, info: dict):
        self.info = info
        self.period = info["cycle"]["period"]
        self.parts = {p["id"] for p in info["parts"]}
        self.shared = {p["id"] for p in info["parts"] if p["shared"]}
        self.inside = [p["id"] for p in info["parts"] if not p.get("outer")]
        self.shift = {s["id"]: s["shift"] for s in info["sets"]["items"]}
        self.channels = {c["id"]: c for c in info["channels"]}
        self.where = ""
        self.column = None  # the lesson's illustration, as written in its file

    def need(self, ok: bool, problem: str) -> None:
        if not ok:
            raise ValueError(f"{self.where}: {problem}")

    def only(self, given: dict, allowed: set) -> None:
        self.need(not set(given) - allowed, f"unknown {sorted(set(given) - allowed)}")

    # ---------------------------------------------------------- the model's own answers

    def local(self, cylinder: str, at: int) -> int:
        self.need(cylinder in self.shift, f"no cylinder {cylinder!r}")
        self.need(isinstance(at, int) and 0 <= at < self.period, f"{at!r} is not a whole angle from 0 to {self.period - 1}")
        return (at - self.shift[cylinder]) % self.period

    def value(self, channel: str, cylinder: str, at: int) -> float:
        self.need(channel in self.channels, f"no readout {channel!r}")
        c = self.channels[channel]
        return c["values"][at if c.get("shared") else self.local(cylinder, at)]

    def phase(self, cylinder: str, at: int) -> str:
        own = self.local(cylinder, at)
        return next(p["label"] for p in self.info["cycle"]["phases"] if p["from"] <= own < p["to"])

    def next_start(self, at: int) -> str:
        """The cylinder whose cycle starts soonest after an angle."""
        return min(self.shift, key=lambda c: (self.shift[c] - at - 1) % self.period)

    def true(self, fact: dict) -> bool:
        kind, at, cylinder = next(iter(fact)), fact.get("at"), fact.get("set")
        match kind:
            case "phase":
                return self.phase(cylinder, at) == fact["phase"]
            case "next":
                return self.next_start(at) == fact["next"]
            case "starts":
                return self.local(fact["starts"], at) == 0
            case "open":
                return self.value(fact["open"], cylinder, at) > OPEN
            case "shut":
                return self.value(fact["shut"], cylinder, at) == 0
            case "opens" | "shuts":
                # The angle where the readout first shows something, or first shows nothing again.
                before, now = (round(self.value(fact[kind], cylinder, a % self.period), self.channels[fact[kind]]["decimals"]) > 0 for a in (at - 1, at))
                return (before, now) == ((False, True) if kind == "opens" else (True, False))
            case "peak":
                values = self.channels[fact["peak"]]["values"]
                return self.value(fact["peak"], cylinder, at) == max(values)
            case "ratio":
                # What one readout is to another, to as many digits as the published figure has.
                over, under = (self.value(channel, cylinder, at) for channel in fact["ratio"])
                figure = f"{self.dim(fact['is'])['value']:g}"
                return f"{over / under:.{len(figure.partition('.')[2])}f}" == figure
            case "gone":
                # How much of its way down a channel has gone, in percent.
                values = self.channels[fact["gone"]]["values"]
                return round(100 * (max(values) - self.value(fact["gone"], cylinder, at)) / (max(values) - min(values))) == fact["percent"]
            case "same":
                return all(len({self.value(fact["same"], c, a) for c in fact["sets"]}) == 1 for a in range(self.period))
            case "moves":
                return round(self.value(fact["moves"], "1", fact["to"]) - self.value(fact["moves"], "1", fact["from"]), 6) == fact["by"]
            case "order":
                starts = [self.shift[c] for c in fact["order"]]
                return len(starts) == len(self.shift) and all((b - a) % self.period == fact["every"] for a, b in zip(starts, starts[1:] + starts[:1]))
            case "rising" | "falling":
                steps = [self.value(fact[kind], c, (at + 1) % self.period) - self.value(fact[kind], c, at) for c in fact["sets"]]
                return all(s > 0 if kind == "rising" else s < 0 for s in steps)
        self.need(False, f"unknown fact {fact}")

    # ---------------------------------------------------------- one lesson

    def words(self, text: str) -> str:
        """Copy with the model's numbers filled in."""
        self.need(not re.search(r"\d\.\d", text), f"type a number from the model as {{readout cylinder@angle}} or {{dimension}}: {text!r}")

        def fill(found: re.Match) -> str:
            channel, cylinder, at = found.groups()
            value, c = self.value(channel, cylinder, int(at)), self.channels[channel]
            return f"{value:.{c['decimals']}f}".replace("-", "\N{MINUS SIGN}") + {"in": " in", "°": "°", "": ""}[c["unit"]]

        done = SIZE.sub(lambda found: self.size_text(found[1]), FILLED.sub(fill, text))
        self.need("{" not in done and "}" not in done, f"could not fill in {text!r}")
        return done

    def dim(self, key: str) -> dict:
        self.need(key in self.info["dims"], f"no dimension {key!r}")
        self.need(self.info["dims"][key]["confidence"] != "estimated", f"{key} is an estimate, so a lesson can't state it")
        return self.info["dims"][key]

    def size_text(self, key: str) -> str:
        d = self.dim(key)
        return f"{d['value']:g}" + {"in": " in", "ratio": "", "deg": "°", "cu in": " cubic inches"}[d["unit"]]

    def names(self, listed: list, groups: dict) -> list:
        """Part ids, with each group's name swapped for what is in it. Two groups are always there."""
        groups = {"everything": sorted(self.parts), "inside": self.inside} | groups
        found = [part for name in listed for part in (self.names(groups[name], groups) if name in groups else [name])]
        self.need(set(found) <= self.parts, f"no part called {sorted(set(found) - self.parts)}")
        return list(dict.fromkeys(found))

    def look(self, given: dict, groups: dict, sets: list) -> dict:
        """The parts of a scene that can change once a question is answered."""
        out = dict(given)
        if "lit" in given:
            out["lit"] = self.names(given["lit"], groups)
        for view in {"view", "beside"} & set(given):
            self.only(given[view], {"from", "frame", "lens", "room", "up"})
            self.need("up" not in given[view] or (len(given[view]["up"]) == 3 and any(given[view]["up"])), "up is a direction, [x, y, z]")
            for angle in given[view].get("room", []):
                self.local(sets[0], angle)
            self.need(len(given[view]["from"]) == 3 and any(given[view]["from"]), "a view looks from [x, y, z]")
            out[view] = given[view] | {"frame": self.names(given[view]["frame"], groups)}
        for channel in given.get("compare", []):
            self.need(channel == "phase" or channel in self.channels, f"no readout {channel!r}")
        for label in given.get("labels", []):
            self.only(label, {"part", "set", "say", "side", "off"})
            self.need("off" not in label or (len(label["off"]) == 3 and max(map(abs, label["off"])) <= 1), "`off` is [x, y, z] in shares of the part's reach")
            self.need(label.get("side") in {None, "left", "right"}, f"a label goes left or right: {label}")
            self.need(label["part"] in self.parts and label.get("set") in {None, *sets}, f"nothing to label: {label}")
            self.need("set" in label or label["part"] in self.shared, f"every cylinder has a {label['part']}, so its label needs a `set`")
        self.need(len(given.get("labels", [])) <= 3, "more than three labels")
        for kind in {"column", "fill"} & set(given):
            # A lesson has one illustration, of either kind. The viewer calls both a column.
            self.need(self.column is not None and ("around" in self.column) == (kind == "fill"), f"the lesson has no `{kind}` to draw")
            out.pop(kind)
            out["column"] = given[kind]
        if "parts" in given:
            out["parts"] = self.names(given["parts"], groups)
            if set(out["parts"]) == self.parts:
                del out["parts"]  # the viewer takes that to mean all of them
        return out

    def illustration(self, given: dict) -> dict:
        """A block of gas over a piston. Every size comes from a published dimension.

        The space left at the top follows from the compression ratio: (travel + rest) / rest.
        """
        self.need(set(given) == COLUMN, f"`column` needs {sorted(COLUMN)}")
        self.need(given["part"] in self.parts and given["reads"] in self.channels, "`column` stands on a part and follows a readout")
        wide, travel, ratio = (self.dim(given[key])["value"] for key in ("wide", "travel", "ratio"))
        values = self.channels[given["reads"]]["values"]
        self.need(abs(max(values) - min(values) - travel) < 0.001, f"{given['reads']} doesn't move by {given['travel']}")
        return {k: given[k] for k in ("part", "along", "reads", "label", "say", "note")} | {"wide": wide, "most": max(values), "rest": round(travel / (ratio - 1), 5), "unit": INCH}

    def filling(self, given: dict) -> dict:
        """A flat ring in two colors that shows through the spaces between one part and another it turns around."""
        self.need(set(given) == FILL, f"`fill` needs {sorted(FILL)}")
        self.need({given["part"], given["around"]} <= self.shared, "`fill` lies between two parts that serve every cylinder")
        self.need(len(given["colors"]) == len(given["label"]) == 2, "`fill` has two halves, each with a color and a label")
        self.need(all(0 < share < 1 for share in given["reach"]), "`reach` is measured in shares of each part")
        self.need(all("(illustration)" in label for label in given["label"]), "says it is an illustration in each label")
        sides = [sum(a * b for a, b in zip(off, given["toward"], strict=True)) for off in given["off"]]
        self.need(len(sides) == 2 and sides[0] > 0 > sides[1], "each label points into its own half")
        return given

    def step(self, given: dict, groups: dict) -> dict:
        self.only(given, STEP)
        self.need(NEEDED <= set(given), f"missing {sorted(NEEDED - set(given))}")
        for fact in given.get("facts", []):
            self.need(self.true(fact), f"the model disagrees with {fact}")
        sets, at = given["sets"], given["at"]
        for cylinder in sets:
            self.local(cylinder, at)
        out = self.look({k: v for k, v in given.items() if k != "facts"}, groups, sets)
        shown = set(self.names(given["parts"], groups))
        named = {given["names"]} if "names" in given else set()
        drawn = {m["part"] for m in given.get("marks", [])}
        used = set(out.get("lit", [])) | set(out.get("beside", {}).get("frame", [])) | named | drawn
        self.need(used <= shown, "uses a part it does not show")
        # A view can leave room for the parts that a layer brings in.
        ever = shown.union(*(self.names(layer["parts"], groups) for layer in given.get("layers", []) if "parts" in layer))
        self.need(set(out["view"]["frame"]) <= ever, "looks at a part it does not show")
        out |= {k: self.words(given[k]) for k in ("title", "text", "deeper") if k in given}
        self.need(len(out["text"].split()) <= WORDS, f"{len(out['text'].split())} words, over {WORDS}")
        if "ask" in given:
            ask = given["ask"]
            self.only(ask, ASK)
            for choice in ask["choices"]:
                self.only(choice, {"say", "right", "reply", "parts"})
                self.need(set(self.names(choice.get("parts", []), groups)) <= shown, "an answer is a part it does not show")
            self.need(sum(c.get("right", False) for c in ask["choices"]) == 1, "needs exactly one right answer")
            self.need("settles" not in ask or {"hidden", "found"} <= set(ask), "says what settles it but not `hidden` and `found`")
            self.need("hidden" not in ask or "found" in ask or not {"turn", "places", "layers"} & set(given), "can be found by doing, so it needs `found`")
            self.only(ask.get("after", {}), AFTER)
            out["ask"] = {k: self.words(v) if isinstance(v, str) else v for k, v in ask.items()}
            out["ask"]["choices"] = [
                c | {k: self.words(c[k]) for k in ("say", "reply")} | ({"parts": self.names(c["parts"], groups)} if "parts" in c else {}) for c in ask["choices"]
            ]
            if "after" in ask:
                after = out["ask"]["after"] = self.look(ask["after"], groups, sets)
                then = set(self.names(ask["after"]["parts"], groups)) if "parts" in ask["after"] else shown
                self.need(set(after.get("lit", [])) | set(after.get("view", {}).get("frame", [])) <= then, "an answer uses a part it does not show")
        if "turn" in given:
            self.only(given["turn"], TURN)
            self.need(0 < given["turn"]["by"] <= self.period, "turns forward, by one cycle at most")
            times, then = given["turn"].get("times", 1), given["turn"].get("then")
            self.need(times == 1 or ("again" in given["turn"] and isinstance(then, list) and len(then) == times), "several turns need `again`, and a `then` for each")
            out["turn"] = {k: [self.words(t) for t in v] if isinstance(v, list) else self.words(v) if isinstance(v, str) else v for k, v in given["turn"].items()}
        if "layers" in given:
            out["layers"] = []
            for layer in given["layers"]:
                self.only(layer, LAYER)
                self.need({"say", "then"} <= set(layer), "a layer needs `say` and `then`")
                shown = set(self.names(layer["parts"], groups)) if "parts" in layer else shown
                sets = layer.get("sets", sets)
                peeled = self.look(layer, groups, sets) | {k: self.words(layer[k]) for k in ("say", "then")}
                self.need(set(peeled.get("lit", [])) | set(peeled.get("view", {}).get("frame", [])) <= shown, "uses a part it does not show")
                out["layers"].append(peeled)
        if "places" in given:
            places = given["places"]
            self.need(set(places) == PLACES, f"`places` needs {sorted(PLACES)}")
            for place in places["items"]:
                self.need(set(place) == {"at", "say", "then"} and place["at"], "a place needs `at`, `say` and `then`")
                for angle in place["at"]:
                    self.local(sets[0], angle)
                self.need(at not in place["at"], "starts at a place that is there to be found")
            out["places"] = places | {"then": self.words(places["then"]), "items": [p | {k: self.words(p[k]) for k in ("say", "then")} for p in places["items"]]}
        for angle in given.get("flip", []):
            self.local(sets[0], angle)
        self.need("beside" in given or "apart" not in given, "starts side by side but has no `beside` view")
        self.need("beside" not in given or len(sets) > 1, "nothing to show side by side")
        self.need(given.get("chart") in {None, "lines", "strips"}, f"no chart {given.get('chart')!r}")
        drawable = {c["id"] for c in self.channels.values() if c.get("chart")}
        self.need("lines" not in given or (given.get("chart") == "lines" and set() < set(given["lines"]) <= drawable), "`lines` picks from the lines of the lift chart")
        self.need(not {"turn", "layers"} <= set(given), "a step has a turn or layers, not both")
        if "slice" in given:
            cut = given["slice"]
            self.need(set(cut) == SLICE and {cut["part"], cut["around"]} <= shown, f"a slice needs {sorted(SLICE)}, of parts it shows")
            self.need(cut["wide"] in self.info["dims"], f"no dimension {cut['wide']!r}")
            out["slice"] = cut | {"wide": self.info["dims"][cut["wide"]]["value"], "unit": INCH}
        for mark in given.get("marks", []):
            self.need(set(mark) == MARK, f"a mark needs {sorted(MARK)}")
            self.need(0 <= mark["from"] < mark["to"] <= 1 and 0 < mark["wide"] < 0.5, "a mark is measured in shares of its part")
        for kind, keys in ("next", NEXT), ("pairs", PAIRS):
            if kind in given:
                self.need(set(given[kind]) == keys, f"`{kind}` needs {sorted(keys)}")
                self.need(set(sets) == set(self.shift) and "names" in given, f"`{kind}` needs every cylinder, and `names`")
                out[kind] = {k: self.words(v) if isinstance(v, str) else v for k, v in given[kind].items()}
        if "source" in given:
            for source in given["source"] if isinstance(given["source"], list) else [given["source"]]:
                self.need(set(source) == {"title", "url"} and source["url"].startswith("https://"), "a source needs a title and an https address")
        return out

    def lesson(self, given: dict, name: str) -> dict:
        self.where = name
        self.only(given, LESSON)
        self.need(given["id"] == name, f"id should be {name!r}")
        self.need(not {"column", "fill"} <= set(given), "a lesson has one illustration")
        self.column = given.get("column") or given.get("fill")
        column = {"column": self.illustration(given["column"])} if "column" in given else {"column": self.filling(given["fill"])} if "fill" in given else {}
        steps = []
        for step in given["step"]:
            self.where = f"{name}, step {step.get('id', len(steps) + 1)}"
            steps.append(self.step(step, given.get("groups", {})))
            self.need("beside" not in step or set(given.get("views", {})) == VIEWS, f"side by side needs `views` with {sorted(VIEWS)}")
        self.need(len({s["id"] for s in steps}) == len(steps), "two steps share an id")
        return {k: given[k] for k in ("id", "title", "about", "phase", "views") if k in given} | column | {"steps": steps}

    def note(self, given: dict, headings: dict, sources: dict, lessons: dict) -> dict:
        """What a part does and how it fits in. Every line says where it comes from."""
        self.where = f"note on {'/'.join(given.get('parts', []))}"
        self.only(given, {"parts", "lesson", *headings})
        self.need(bool(given.get("parts")) and set(given["parts"]) <= self.parts, "names a part the model doesn't have")
        lines, cited = [], []
        for key, heading in headings.items():
            if key not in given:
                continue
            text, *where = given[key]
            self.need(bool(where), f"`{key}` doesn't say where it comes from")
            self.need(set(where) <= {"model", *sources}, f"no source {sorted(set(where) - {'model', *sources})}")
            self.need(len(text.split()) <= LINE, f"`{key}` is {len(text.split())} words, over {LINE}")
            lines.append([heading, self.words(text)])
            cited += [w for w in where if w != "model"]
        self.need(bool(lines), "says nothing")
        for source in (sources[c] for c in cited):
            self.need(source.get("url", "").startswith("https://"), f"a source needs an https address: {source}")
        out = {"parts": given["parts"], "lines": lines, "sources": [{k: sources[c][k] for k in ("title", "url")} for c in dict.fromkeys(cited)]}
        if "lesson" in given:
            link = given["lesson"]
            self.need(set(link) == {"id", "step", "say"} and link["step"] in lessons.get(link["id"], {}), f"no such step: {link}")
            shown = lessons[link["id"]][link["step"]]
            self.need(shown is None or bool(set(given["parts"]) & shown), "links to a step that never shows the part")
            out["lesson"] = link
        return out

    def notes(self, given: dict, lessons: list) -> list:
        steps = {x["id"]: {s["id"]: self.ever(s) for s in x["steps"]} for x in lessons}
        out = [self.note(n, given["headings"], self.info["sources"] | given["sources"], steps) for n in given["note"]]
        parts = [part for n in out for part in n["parts"]]
        self.where = "notes"
        self.need(len(set(parts)) == len(parts), "a part has two notes")
        return out

    @staticmethod
    def ever(step: dict) -> set | None:
        """The parts a packed step shows at any point, or None for all of them."""
        scenes = [step, *step.get("layers", []), step.get("ask", {}).get("after", {"parts": []})]
        return None if any("parts" not in s for s in scenes) else {part for s in scenes for part in s["parts"]}


def pack(info: dict, folder: Path = LESSONS, notes: Path = NOTES) -> str:
    """Every lesson, in order, and every note, as the text of the file the viewer reads."""
    given = sorted(((tomllib.loads(p.read_text(encoding="utf-8")), p.stem) for p in folder.glob("*.toml")), key=lambda g: g[0]["order"])
    checker = Checker(info)
    # The viewer compares the hash, so a page left open never mixes a lesson with another model.
    lessons = [checker.lesson(*g) for g in given]
    out = {"sourceHash": info["sourceHash"], "lessons": lessons, "notes": checker.notes(tomllib.loads(notes.read_text(encoding="utf-8")), lessons)}
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(text.encode()) > SIZE_LIMIT:
        raise ValueError(f"lessons are {len(text.encode()):,} bytes, over the {SIZE_LIMIT:,} limit")
    return text


def listed(index: str, packed: str) -> str:
    """The index of models, with the parts that have a note filled in."""
    out = json.loads(index)
    for model in out["models"]:
        if model.get("lessons") == OUT.name:
            model["notes"] = [part for note in json.loads(packed)["notes"] for part in note["parts"]]
    return json.dumps(out, indent=2) + "\n"


if __name__ == "__main__":
    packed = pack(explorer_info())
    OUT.write_text(packed, encoding="utf-8", newline="\n")
    INDEX.write_text(listed(INDEX.read_text(encoding="utf-8"), packed), encoding="utf-8", newline="\n")
    print(f"viewer/public/models/{OUT.name}  {OUT.stat().st_size:,} bytes")
