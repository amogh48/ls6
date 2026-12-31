"""The README's list of estimates, commands and links match the repo."""

import json
import re
import runpy
import tomllib

from conftest import ROOT
from ls6 import spec

TEXT = (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_estimate_is_listed():
    assert runpy.run_path(str(ROOT / "scripts" / "estimates.py"))["update"](TEXT) == TEXT, "run `uv run scripts/estimates.py`"
    dims = spec.load().dims.values()
    guesses = [d for d in dims if d.confidence == "estimated"]
    for d in guesses:
        assert f"| {d.label} | " in TEXT, d.key
    assert f"{len(guesses)} of the {len(dims)} dimensions are estimates, and" in TEXT  # the count near the top


def test_commands_exist():
    scripts = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["scripts"]
    tools = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    used = set(re.findall(r"npm run ([\w-]+)", TEXT))
    assert used and used <= set(scripts)
    named = set(re.findall(r"uv run (ls6-[\w-]+)", TEXT))
    assert named == set(tools)
    for path in re.findall(r"uv run (scripts/\S+?)`", TEXT):
        assert (ROOT / path).is_file(), path


def test_links_lead_somewhere():
    links = re.findall(r"\]\((?!https?://)([^)]+)\)", TEXT)
    assert len(links) > 10
    headings = {re.sub(r"[^\w -]", "", h).lower().replace(" ", "-") for h in re.findall(r"^#+ (.+)$", TEXT, re.M)}
    for link in links:
        assert link[1:] in headings if link.startswith("#") else (ROOT / link).exists(), link
