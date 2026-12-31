"""The data file's own rules: sources, confidence, reference points, recomputation."""

import copy
import re
import tomllib

import pytest

from ls6 import spec as S

RAW = tomllib.loads(S.DATA_FILE.read_text(encoding="utf-8"))
RAW["options"] = {"lift_set": "summit", "pushrod_length": "gauge"}  # whatever the file is set to
OPTIONS = [
    {"lift_set": lift, "pushrod_length": rod}
    for lift in ("summit", "sdparts", "chevrolet")
    for rod in ("gauge", "overall")
]


def broken(group, name, **changes):
    raw = copy.deepcopy(RAW)
    entry = raw["dims"][group][name]
    for key, value in changes.items():
        if value is None:
            entry.pop(key.rstrip("_"), None)
        else:
            entry[key.rstrip("_")] = value
    return raw


@pytest.mark.parametrize("options", OPTIONS, ids=lambda o: "-".join(o.values()))
def test_every_option_loads(options):
    spec = S.load(options=options)
    assert all(d.source and d.confidence in S.CONFIDENCE for d in spec.dims.values())


@pytest.mark.parametrize("options", OPTIONS, ids=lambda o: "-".join(o.values()))
def test_options_can_be_changed_in_the_file(options, tmp_path):
    """Values written beside an expression belong to the defaults, so they must not block a switch."""
    text = S.DATA_FILE.read_text(encoding="utf-8")
    for name, choice in options.items():
        text, count = re.subn(rf'^{name} = "\w+"', f'{name} = "{choice}"', text, flags=re.M)
        assert count == 1
    path = tmp_path / "ls6.toml"
    path.write_text(text, encoding="utf-8")
    assert S.load(path).dims == S.load(options=options).dims


def test_lift_sets():
    got = {}
    for name in ("summit", "sdparts", "chevrolet"):
        s = S.load(options={"lift_set": name})
        got[name] = (s["cam.intake_valve_lift"], s["cam.exhaust_valve_lift"])
        assert s["cam.intake_lobe_lift"] == pytest.approx(got[name][0] / 1.7)
    assert got == {"summit": (0.555, 0.551), "sdparts": (0.551, 0.547), "chevrolet": (0.550, 0.550)}


def test_alternate_choice_keeps_the_others():
    d = S.load(options={"lift_set": "chevrolet"}).dims["cam.intake_valve_lift"]
    assert d.source == ("chevrolet_cam",)
    assert {a["value"] for a in d.alternates} == {0.555, 0.551}


def test_pushrod_conventions():
    gauge = S.load(options={"pushrod_length": "gauge"})
    assert gauge["pushrod.center_distance"] == pytest.approx(7.1056, abs=5e-5)
    overall = S.load(options={"pushrod_length": "overall"})
    assert overall["pushrod.center_distance"] == pytest.approx(7.0725, abs=1e-9)


@pytest.mark.parametrize(
    "raw, message",
    [
        (broken("block", "bore", confidence=None), "confidence"),
        (broken("block", "bore", source=[]), "missing source"),
        (broken("block", "bore", source=["nowhere"]), "unknown source"),
        (broken("cam", "base_radius", confidence="published"), "more than forum"),
        (broken("rod", "length", to=None), "from"),
        (broken("piston", "compression_height", value=1.338), "expr gives"),
        (broken("cam", "lsa", expr="2 * cam.lsa"), "circular"),
        (broken("cam", "lsa", expr="__import__('os').getcwd()"), "unsupported"),
    ],
    ids=["confidence", "no-source", "bad-source", "forum-published", "no-reference-point",
         "stale-value", "circular", "unsafe"],
)
def test_rules_are_enforced(raw, message):
    with pytest.raises(S.SpecError, match=message):
        S.resolve(raw)


def calculated_chain(confidence):
    """bore (published or not) -> a -> b, each written as calculated."""
    raw = copy.deepcopy(RAW)
    raw["dims"]["block"]["bore"]["confidence"] = confidence
    entry = {"label": "Test", "unit": "in", "kind": "thickness", "confidence": "calculated", "source": ["model"]}
    raw["dims"]["chain"] = {"a": entry | {"expr": "2 * block.bore"}, "b": entry | {"expr": "chain.a + 1"}}
    dims = S.resolve(raw).dims
    return dims["chain.a"].confidence, dims["chain.b"].confidence


def test_a_value_calculated_from_an_estimate_is_an_estimate():
    """All the way down the chain, without anyone editing the later entries."""
    assert calculated_chain("published") == ("calculated", "calculated")
    assert calculated_chain("estimated") == ("estimated", "estimated")
    assert S.load().dims["piston.tdc_protrusion"].confidence == "estimated"
    assert S.load().dims["piston.compression_height"].confidence == "estimated"


def test_the_project_brief_is_not_a_source():
    assert not [k for k, s in RAW["sources"].items() if "brief" in f"{k} {s.get('title', '')} {s.get('kind', '')}".lower()]
    assert "brief" not in S.DATA_FILE.read_text(encoding="utf-8").lower()


def test_text_facts_follow_the_same_rules():
    assert S.load()["layout.firing_order"] == "1-8-7-2-6-5-4-3"
    for change, message in (({"confidence": None}, "confidence"), ({"source": []}, "missing source"), ({"source": ["ls1tech_layout"]}, "more than forum")):
        with pytest.raises(S.SpecError, match=message):
            S.resolve(broken("layout", "firing_order", **change))
