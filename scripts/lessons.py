"""Checks the lessons in data/lessons against the exported model, then packs them for the viewer.

uv run scripts/lessons.py

A lesson can only name parts, cylinders and readouts the model has. Numbers from the model are
filled in here, never typed, and everything a step lists under `facts` has to be true.
Run it after changing a lesson, and after `ls6-build`.
"""

import json
import re
import struct
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "data" / "lessons"
MODELS = ROOT / "viewer" / "public" / "models"
OUT = MODELS / "ls6.lessons.json"
SIZE_LIMIT = 120_000  # bytes; the viewer fetches them only when someone opens the lessons
WORDS = 60  # in one step's text, so a step fits beside the engine without scrolling
OPEN = 0.01  # inches of lift. Less than this looks shut.

LESSON = {"id", "order", "title", "about", "phase", "views", "groups", "step"}
STEP = {
    "id", "title", "text", "at", "sets", "parts", "lit", "outer", "view", "beside", "apart", "labels", "marks", "compare", "chart",
    "ask", "turn", "flip", "next", "pairs", "names", "deeper", "source", "facts",
}
NEEDED = {"id", "title", "text", "at", "sets", "parts", "view"}
ASK = {"hint", "hidden", "settles", "found", "choices", "after"}
AFTER = {"lit", "compare", "labels", "view"}
TURN = {"by", "seconds", "say", "then", "auto"}
NEXT = {"say", "seconds", "hidden", "then"}
PAIRS = {"rows", "then"}
MARK = {"part", "face", "along", "from", "to", "wide"}
VIEWS = {"together", "apart", "note"}
FILLED = re.compile(r"\{(\w+) (\w+)@(\d+)\}")


def explorer_info(path: Path = MODELS / "ls6.glb") -> dict:
    """The data the viewer reads, from the start of the GLB. Only the shapes after it are compressed."""
    data = path.read_bytes()
    return json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])["asset"]["extras"]["explorer"]


class Checker:
    def __init__(self, info: dict):
        self.info = info
        self.period = info["cycle"]["period"]
        self.parts = {p["id"] for p in info["parts"]}
        self.shift = {s["id"]: s["shift"] for s in info["sets"]["items"]}
        self.channels = {c["id"]: c for c in info["channels"]}
        self.where = ""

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
            case "same":
                return all(len({self.value(fact["same"], c, a) for c in fact["sets"]}) == 1 for a in range(self.period))
            case "moves":
                return round(self.value(fact["moves"], "1", fact["to"]) - self.value(fact["moves"], "1", fact["from"]), 6) == fact["by"]
            case "order":
                starts = [self.shift[c] for c in fact["order"]]
                return len(starts) == len(self.shift) and all((b - a) % self.period == fact["every"] for a, b in zip(starts, starts[1:] + starts[:1]))
            case "rising":
                return all(self.value(fact["rising"], c, (at + 1) % self.period) > self.value(fact["rising"], c, at) for c in fact["sets"])
        self.need(False, f"unknown fact {fact}")

    # ---------------------------------------------------------- one lesson

    def words(self, text: str) -> str:
        """Copy with the model's numbers filled in."""
        self.need(not re.search(r"\d\.\d", text), f"type a number from the model as {{readout cylinder@angle}}: {text!r}")

        def fill(found: re.Match) -> str:
            channel, cylinder, at = found.groups()
            value, c = self.value(channel, cylinder, int(at)), self.channels[channel]
            return f"{value:.{c['decimals']}f}".replace("-", "\N{MINUS SIGN}") + {"in": " in", "°": "°", "": ""}[c["unit"]]

        done = FILLED.sub(fill, text)
        self.need("{" not in done and "}" not in done, f"could not fill in {text!r}")
        return done

    def names(self, listed: list, groups: dict) -> list:
        """Part ids, with each group's name swapped for what is in it."""
        found = [part for name in listed for part in (self.names(groups[name], groups) if name in groups else [name])]
        self.need(set(found) <= self.parts, f"no part called {sorted(set(found) - self.parts)}")
        return list(dict.fromkeys(found))

    def look(self, given: dict, groups: dict, sets: list) -> dict:
        """The parts of a scene that can change once a question is answered."""
        out = dict(given)
        if "lit" in given:
            out["lit"] = self.names(given["lit"], groups)
        for view in {"view", "beside"} & set(given):
            self.only(given[view], {"from", "frame", "lens", "room"})
            for angle in given[view].get("room", []):
                self.local(sets[0], angle)
            self.need(len(given[view]["from"]) == 3 and any(given[view]["from"]), "a view looks from [x, y, z]")
            out[view] = given[view] | {"frame": self.names(given[view]["frame"], groups)}
        for channel in given.get("compare", []):
            self.need(channel == "phase" or channel in self.channels, f"no readout {channel!r}")
        for label in given.get("labels", []):
            self.only(label, {"part", "set", "say"})
            self.need(label["part"] in self.parts and label.get("set") in {None, *sets}, f"nothing to label: {label}")
        self.need(len(given.get("labels", [])) <= 3, "more than three labels")
        return out

    def step(self, given: dict, groups: dict) -> dict:
        self.only(given, STEP)
        self.need(NEEDED <= set(given), f"missing {sorted(NEEDED - set(given))}")
        for fact in given.get("facts", []):
            self.need(self.true(fact), f"the model disagrees with {fact}")
        sets, at = given["sets"], given["at"]
        for cylinder in sets:
            self.local(cylinder, at)
        out = self.look({k: v for k, v in given.items() if k != "facts"}, groups, sets)
        out["parts"] = self.names(given["parts"], groups)
        named = {given["names"]} if "names" in given else set()
        drawn = {m["part"] for m in given.get("marks", [])}
        used = set(out.get("lit", [])) | set(out["view"]["frame"]) | set(out.get("beside", {}).get("frame", [])) | named | drawn
        self.need(used <= set(out["parts"]), "uses a part it does not show")
        out |= {k: self.words(given[k]) for k in ("title", "text", "deeper") if k in given}
        self.need(len(out["text"].split()) <= WORDS, f"{len(out['text'].split())} words, over {WORDS}")
        if "ask" in given:
            ask = given["ask"]
            self.only(ask, ASK)
            for choice in ask["choices"]:
                self.only(choice, {"say", "right", "reply"})
            self.need(sum(c.get("right", False) for c in ask["choices"]) == 1, "needs exactly one right answer")
            self.need("settles" not in ask or {"hidden", "found"} <= set(ask), "says what settles it but not `hidden` and `found`")
            self.only(ask.get("after", {}), AFTER)
            out["ask"] = {k: self.words(v) if isinstance(v, str) else v for k, v in ask.items()}
            out["ask"]["choices"] = [c | {k: self.words(c[k]) for k in ("say", "reply")} for c in ask["choices"]]
            if "after" in ask:
                out["ask"]["after"] = self.look(ask["after"], groups, sets)
        if "turn" in given:
            self.only(given["turn"], TURN)
            self.need(0 < given["turn"]["by"] <= self.period, "turns forward, by one cycle at most")
            out["turn"] = {k: self.words(v) if isinstance(v, str) else v for k, v in given["turn"].items()}
        for angle in given.get("flip", []):
            self.local(sets[0], angle)
        self.need("beside" in given or "apart" not in given, "starts side by side but has no `beside` view")
        self.need("beside" not in given or len(sets) > 1, "nothing to show side by side")
        self.need(given.get("chart") in {None, "lines", "strips"}, f"no chart {given.get('chart')!r}")
        for mark in given.get("marks", []):
            self.need(set(mark) == MARK, f"a mark needs {sorted(MARK)}")
            self.need(0 <= mark["from"] < mark["to"] <= 1 and 0 < mark["wide"] < 0.5, "a mark is measured in shares of its part")
        for kind, keys in ("next", NEXT), ("pairs", PAIRS):
            if kind in given:
                self.need(set(given[kind]) == keys, f"`{kind}` needs {sorted(keys)}")
                self.need(set(sets) == set(self.shift) and "names" in given, f"`{kind}` needs every cylinder, and `names`")
                out[kind] = {k: self.words(v) if isinstance(v, str) else v for k, v in given[kind].items()}
        if "source" in given:
            self.need(set(given["source"]) == {"title", "url"} and given["source"]["url"].startswith("https://"), "a source needs a title and an https address")
        return out

    def lesson(self, given: dict, name: str) -> dict:
        self.where = name
        self.only(given, LESSON)
        self.need(given["id"] == name, f"id should be {name!r}")
        steps = []
        for step in given["step"]:
            self.where = f"{name}, step {step.get('id', len(steps) + 1)}"
            steps.append(self.step(step, given.get("groups", {})))
            self.need("beside" not in step or set(given.get("views", {})) == VIEWS, f"side by side needs `views` with {sorted(VIEWS)}")
        self.need(len({s["id"] for s in steps}) == len(steps), "two steps share an id")
        return {k: given[k] for k in ("id", "title", "about", "phase", "views") if k in given} | {"steps": steps}


def pack(info: dict, folder: Path = LESSONS) -> str:
    """Every lesson, in order, as the text of the file the viewer reads."""
    given = sorted(((tomllib.loads(p.read_text(encoding="utf-8")), p.stem) for p in folder.glob("*.toml")), key=lambda g: g[0]["order"])
    checker = Checker(info)
    # The viewer compares the hash, so a page left open never mixes a lesson with another model.
    text = json.dumps({"sourceHash": info["sourceHash"], "lessons": [checker.lesson(*g) for g in given]}, ensure_ascii=False, separators=(",", ":")) + "\n"
    if len(text.encode()) > SIZE_LIMIT:
        raise ValueError(f"lessons are {len(text.encode()):,} bytes, over the {SIZE_LIMIT:,} limit")
    return text


if __name__ == "__main__":
    OUT.write_text(pack(explorer_info()), encoding="utf-8", newline="\n")
    print(f"viewer/public/models/{OUT.name}  {OUT.stat().st_size:,} bytes")
