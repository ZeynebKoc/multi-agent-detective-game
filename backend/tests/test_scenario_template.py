from pathlib import Path

from app.scenario.models import CharacterRole
from app.scenario.parser import discover_scenario_files, load_scenario

SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "scenarios"
TEMPLATE_PATH = SCENARIOS_DIR / "_template.md"


def test_template_exists():
    assert TEMPLATE_PATH.is_file()


def test_template_is_a_valid_scenario():
    scenario = load_scenario(TEMPLATE_PATH)
    assert scenario.id == "ornek-senaryo"
    assert scenario.language == "tr"
    assert len(scenario.timeline) >= 1
    assert len(scenario.hints) == 3
    roles = [c.role for c in scenario.characters]
    assert roles.count(CharacterRole.KILLER) == 1
    assert CharacterRole.WITNESS in roles
    assert CharacterRole.INNOCENT in roles
    assert scenario.topics


def test_template_is_not_discovered_as_a_scenario():
    assert TEMPLATE_PATH not in discover_scenario_files(SCENARIOS_DIR)
