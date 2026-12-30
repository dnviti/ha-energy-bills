"""Translations are complete and match the code."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest
import yaml

ROOT = Path(__file__).parent.parent / "custom_components" / "energy_bills"
STRINGS = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))


def flat(data: dict, path: str = "") -> dict[str, str]:
    out = {}
    for key, value in data.items():
        name = f"{path}.{key}"
        out |= flat(value, name) if isinstance(value, dict) else {name: value}
    return out


@pytest.mark.parametrize("language", ["en", "it"])
def test_same_keys_and_placeholders(language):
    texts = flat(json.loads((ROOT / f"translations/{language}.json").read_text(encoding="utf-8")))
    source = flat(STRINGS)
    assert texts.keys() == source.keys()
    for key, text in texts.items():
        assert text
        assert set(re.findall(r"{\w+}", text)) == set(re.findall(r"{\w+}", source[key])), key
    if language == "en":
        assert texts == source


def test_every_error_has_a_text():
    code = "\n".join(path.read_text(encoding="utf-8") for path in ROOT.glob("*.py"))
    used = set(re.findall(r'BillsError\(\s*"(\w+)"', code))
    used |= {f"ai_{reason}" for reason in re.findall(r'AiClientError\(\s*"(\w+)"', code)}
    used |= {f"ai_{reason}" for reason in re.findall(r'reason(?:, rejected)? = "(\w+)"', code)}
    used |= {"offer_without_electricity_price", "offer_without_gas_price"}
    assert used == set(STRINGS["exceptions"])


def test_actions_and_entities_have_names_and_icons():
    actions = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
    icons = json.loads((ROOT / "icons.json").read_text(encoding="utf-8"))
    assert actions.keys() == STRINGS["services"].keys() == icons["services"].keys()
    for name, action in actions.items():
        assert action["fields"].keys() == STRINGS["services"][name]["fields"].keys()
    for platform, entities in STRINGS["entity"].items():
        assert entities.keys() == icons["entity"][platform].keys()
