"""The timing chain, measured from the exported GLB: two to one, in the teeth, and never stretched."""

import copy
import math
import tomllib

import numpy as np
import pytest
from conftest import rotate

from ls6 import export, kinematics, layout, spec, timing

RAW = tomllib.loads(spec.DATA_FILE.read_text(encoding="utf-8"))
APART = 4.914  # Summit's cam to crank


def changed(**values):
    raw = copy.deepcopy(RAW)
    for key, value in values.items():
        group, name = key.split("__")
        raw["dims"][group][name]["value"] = value
        raw["dims"][group][name].pop("expr", None)
    return kinematics.Mechanism(spec.resolve(raw, check=False))


def edges(points, radius):
    """Middle angles, in degrees, of each bunch of points this far from the axis."""
    away = np.hypot(points[:, 0], points[:, 1])
    turn = np.sort(np.degrees(np.arctan2(points[:, 1], points[:, 0]))[np.abs(away - radius) < 1e-3] % 360)
    breaks = np.flatnonzero(np.diff(np.r_[turn, turn[0] + 360]) > 3) + 1
    turn = np.r_[turn[breaks[-1] % len(turn):], turn[: breaks[-1] % len(turn)] + 360]
    return np.array([b.mean() for b in np.split(turn, np.flatnonzero(np.diff(turn) > 3) + 1)])


@pytest.fixture(scope="module")
def links(model):
    """Every link's trailing pin and turn at every stored sample, with the crank angle of each sample."""
    nodes = [n for n, _, _ in model.pieces("chain")]
    spots = np.array([model.tracks[n, "translation"] for n in nodes]) / 0.0254
    turns = np.array([model.tracks[n, "rotation"] for n in nodes])
    return spots, turns, np.linspace(0, 720, spots.shape[1]), [model.mesh_of(n) for n in nodes]


@pytest.mark.parametrize("part, turns_with", [
    ("crank_sprocket", "crank"), ("cam_sprocket", "cam"), ("cam_sprocket_bolts", "cam"), ("balancer", "crank"),
    ("crank_bolt", "crank"), ("reluctor", "crank"), ("flywheel", "crank"), ("flywheel_bolts", "crank"),
])
def test_turns_exactly_with_the_crank_or_cam(model, part, turns_with):
    for own, other in zip(model.motion(part), model.motion(turns_with)):
        assert np.array_equal(own, other)


def test_two_to_one_by_counting_teeth(model, mech):
    """Counted on the finished sprockets, by the floors between their teeth."""
    s, floors = mech.spec, {}
    for which, want in (("crank", 22), ("cam", 44)):
        radius = s["chain.pitch"] / 2 / math.sin(math.pi / want) - s["chain.roller"] / 2 - s["chain.roller_gap"]
        floors[which] = edges(model.points(f"{which}_sprocket"), radius)
        assert len(floors[which]) == want
        assert np.allclose(np.diff(floors[which]), 360 / want, atol=0.02)
    assert len(floors["cam"]) == 2 * len(floors["crank"])
    crank, cam = (np.degrees(np.unwrap(2 * np.arctan2(q[:, 2], q[:, 3]))) for q in (model.motion(p)[1] for p in ("crank_sprocket", "cam_sprocket")))
    assert crank[-1] - crank[0] == pytest.approx(-720, abs=1e-3)
    assert cam[-1] - cam[0] == pytest.approx(-360, abs=1e-3)
    assert np.abs((crank - crank[0]) - 2 * (cam - cam[0])).max() < 0.02


def test_every_link_stays_one_pitch_long_and_joined_to_the_next(links, mech):
    spots, turns, _, kinds = links
    assert len(spots) == 60 and sorted(kinds.count(k) for k in set(kinds)) == [30, 30]
    assert all(a != b for a, b in zip(kinds, kinds[1:] + kinds[:1]))  # inner and outer take turns
    ends = spots + rotate(turns, np.array([[0, mech.spec["chain.pitch"], 0]]))[..., 0, :]
    off = np.linalg.norm(ends - np.roll(spots, -1, axis=0), axis=-1)
    assert off.max() < 4e-4  # well inside the pins' clearance
    assert off.max() < mech.spec["chain.pin_gap"] / 2


def test_the_loop_has_no_jump(links):
    """A cycle moves the chain 44 links, so it ends with a link of the same kind in every place."""
    spots, turns, _, kinds = links
    for k in range(60):
        after = (k + 44) % 60
        assert np.allclose(spots[k, -1], spots[after, 0], atol=1e-5)
        assert abs(turns[k, -1] @ turns[after, 0]) == pytest.approx(1, abs=1e-6)
        assert kinds[k] == kinds[after]


def test_links_travel_with_the_teeth(links, model, mech):
    """At every sample each pin on a sprocket sits in the middle of a tooth gap, on the pitch circle."""
    spots, _, crank, _ = links
    s = mech.spec
    for which, count, middle, rate in (("crank", 22, 0.0, 1.0), ("cam", 44, APART, 0.5)):
        radius = s["chain.pitch"] / 2 / math.sin(math.pi / count)
        floors = edges(model.points(f"{which}_sprocket"), radius - s["chain.roller"] / 2 - s["chain.roller_gap"])
        rel = spots[..., :2] - [0, middle]
        on = np.abs(np.hypot(rel[..., 0], rel[..., 1]) - radius) < 1e-4
        # The sprocket carries at least the pins its share of the loop needs: about 9 and 25.
        assert on.sum(axis=0).min() >= {22: 9, 44: 25}[count]
        turned = np.degrees(np.arctan2(rel[..., 1], rel[..., 0])) + 45 + rate * crank  # in the sprocket's own frame
        off = (turned - floors[0] + 180 / count) % (360 / count) - 180 / count
        assert np.radians(np.abs(off[on]).max()) * radius < 1e-3


def test_the_chain_runs_down_the_driver_side(links):
    spots, _, _, _ = links
    step = np.diff(spots, axis=1)
    here = (spots[:, 1:] + spots[:, :-1]) / 2
    right, left = (here[..., 0] > 1.5) & (here[..., 1] < 4), (here[..., 0] < -1.5) & (here[..., 1] < 4)
    assert right.any() and (step[right][:, 1] < 0).all()
    assert left.any() and (step[left][:, 1] > 0).all()
    assert np.linalg.norm(step, axis=-1).sum(axis=1) == pytest.approx(np.full(60, 44 * 0.37723), rel=0.01)


def test_between_samples_links_stay_on_the_path(mech):
    path, starts, seconds = export.chain_path(layout.Engine(mech))
    drive = timing.Drive(mech)
    along = drive.first + (np.arange(len(path.position) - 1) + 0.5) / export.CHAIN_STEPS
    halfway = (path.position[1:] + path.position[:-1]) / 2
    assert np.linalg.norm(halfway - drive.link(along, timing.plane(mech)).position, axis=1).max() < 3e-4
    assert starts[-1] + len(seconds) <= len(path.position)


def test_the_pitch_closes_the_loop(mech):
    """Worked out here from the tooth counts and Summit's center distance alone."""
    p = mech.spec["chain.pitch"]
    small, large = (p / 2 / math.sin(math.pi / n) for n in (22, 44))
    lean = math.asin((large - small) / APART)
    length = 2 * APART * math.cos(lean) / p + (math.pi - 2 * lean) * 22 / (2 * math.pi) + (math.pi + 2 * lean) * 44 / (2 * math.pi)
    assert length == pytest.approx(60, abs=1e-3)


@pytest.mark.parametrize("values, message", [
    ({"chain__pitch": 0.375}, "don't close"),
    ({"chain__links": 62}, "don't close"),
    ({"chain__crank_teeth": 21}, "twice"),
])
def test_a_chain_that_cannot_run_is_refused(values, message):
    with pytest.raises(spec.SpecError, match=message):
        timing.Drive(changed(**values))
