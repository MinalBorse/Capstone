# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""ONE NAME. The app is called AI ERP Manager everywhere a person can see it. It used to show three: 'InsightHub' on the sign-in page and the browser tab (the Sprint 3 name),
'Risk Radar' in the banner and in the assistant's instructions, and 'AI ERP Manager' in the sidebar. The folder `radar/` and comments in the code are not names a person sees."""

from pathlib import Path

import pytest

from app import config
from radar.context import RadarContext
from radar.prompts import get_radar_prompt

ROOT = Path(__file__).resolve().parents[2]
NAME = "AI ERP Manager"
OLD = ("InsightHub", "Risk Radar")
SCREENS = [*sorted((ROOT / "views").glob("*.py")), ROOT / "streamlit_app.py"]


def shown_text(path: Path) -> str:
    """The text of a page file WITHOUT its comments and its opening description: only what can reach the screen."""
    lines = [
        line.split("  #")[0]
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    ]
    body = "\n".join(lines)
    return (
        body.split('"""', 2)[2]
        if body.lstrip().startswith('"""') and body.count('"""') >= 2
        else body
    )


def test_the_app_has_one_name_in_its_settings_and_the_browser_tab():
    assert config.APP_NAME == NAME
    assert "page_title=APP_NAME" in (ROOT / "streamlit_app.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("page", SCREENS, ids=lambda p: p.name)
def test_no_page_shows_an_old_name(page):
    text = shown_text(page)
    for old in OLD:
        assert old not in text, f"{page.name} still shows '{old}'"


def test_the_banner_names_the_app_once_and_the_pages_add_no_second_name():
    assert 'eyebrow="Risk Radar"' not in (ROOT / "radar" / "page.py").read_text(encoding="utf-8")
    components = (ROOT / "app" / "ui" / "components.py").read_text(encoding="utf-8")
    assert f'brand = "{NAME}"' in components


def test_the_assistant_and_the_team_call_themselves_by_the_one_name():
    for department in ("Purchasing", "Logistics", "Production"):
        prompt = get_radar_prompt(RadarContext("u", "User", "analyst", department))
        assert NAME in prompt and not any(old in prompt for old in OLD), department
    team = (ROOT / "radar" / "team.py").read_text(encoding="utf-8")
    assert team.count(f"of the {NAME} team") == 2 and "Risk Radar team" not in team


def test_the_logos_that_can_be_shown_carry_the_one_name():
    for name in ("logo_steel.svg", "logo.svg", "icon.svg", "icon_steel.svg"):
        svg = (ROOT / "assets" / name).read_text(encoding="utf-8")
        assert "InsightHub" not in svg and NAME in svg, name
    assert "InsightHub" in (ROOT / "assets" / "logo.sprint3.svg").read_text(
        encoding="utf-8"
    )  # the Sprint 3 logo is history and is kept as it was
