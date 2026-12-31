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
        (broken("rod", "width", confidence="calculated"), "calculated from estimated"),
        (broken("rod", "length", to=None), "from"),
        (broken("piston", "compression_height", value=1.338), "expr gives"),
        (broken("cam", "lsa", expr="2 * cam.lsa"), "circular"),
        (broken("cam", "lsa", expr="__import__('os').getcwd()"), "unsupported"),
    ],
    ids=["confidence", "no-source", "bad-source", "forum-published", "calc-from-estimate",
         "no-reference-point", "stale-value", "circular", "unsafe"],
)
def test_rules_are_enforced(raw, message):
    with pytest.raises(S.SpecError, match=message):
        S.resolve(raw)
