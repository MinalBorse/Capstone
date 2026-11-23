# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The model comes from ONE place (get_llm): cloud or local, with temperature and reasoning effort. The admin sees where data goes."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from app.config import ConfigError, data_stays_local, llm_provider, where_data_goes
from app.llm import REASONING_EFFORTS, get_llm

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in (
        "LLM_PROVIDER",
        "LOCAL_BASE_URL",
        "LOCAL_MODEL",
        "LANGSMITH_TRACING",
        "LANGSMITH_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")


def test_the_default_is_the_cloud_model_with_temperature_zero_and_no_reasoning_setting():
    llm = get_llm("vendor/some-model")
    assert (
        llm.model_name == "vendor/some-model"
        and llm.openai_api_base == "https://openrouter.ai/api/v1"
        and llm.temperature == 0
    )
    assert not llm.extra_body and llm_provider() == "openrouter"


def test_temperature_and_reasoning_effort_are_passed_on_and_checked():
    llm = get_llm("vendor/some-model", temperature=0.7, reasoning_effort="low")
    assert llm.temperature == 0.7 and llm.extra_body == {"reasoning": {"effort": "low"}}
    for effort in REASONING_EFFORTS:
        assert get_llm("vendor/some-model", reasoning_effort=effort).extra_body == {
            "reasoning": {"effort": effort}
        }
    for bad in (-0.1, 2.5):
        with pytest.raises(ValueError, match="temperature"):
            get_llm("vendor/some-model", temperature=bad)
    with pytest.raises(ValueError, match="reasoning_effort"):
        get_llm("vendor/some-model", reasoning_effort="maximum")


def test_the_cloud_model_still_needs_a_valid_key_and_a_local_model_needs_none(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(ConfigError, match="API key"):
        get_llm("vendor/some-model")
    monkeypatch.setenv("LLM_PROVIDER", "local")
    assert (
        get_llm("vendor/some-model").openai_api_base == "http://localhost:1234/v1"
    )  # no key needed: nothing leaves this computer


def test_a_local_model_uses_the_local_address_and_name_and_ignores_the_cloud_choice(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("LOCAL_BASE_URL", "http://localhost:11434/v1")  # Ollama
    monkeypatch.setenv("LOCAL_MODEL", "qwen2.5-7b-instruct")
    llm = get_llm(
        "openai/gpt-6-luna", reasoning_effort="high"
    )  # the admin's cloud choice and a cloud-only setting
    assert (
        llm.openai_api_base == "http://localhost:11434/v1"
        and llm.model_name == "qwen2.5-7b-instruct"
        and not llm.extra_body
    )


def test_an_unknown_provider_is_a_clear_setup_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "somewhere-else")
    with pytest.raises(ConfigError, match="LLM_PROVIDER"):
        get_llm()


@pytest.mark.parametrize(
    "provider,tracing,stays,doors",
    [
        ("openrouter", False, False, 1),
        ("openrouter", True, False, 2),
        ("local", True, False, 1),
        ("local", False, True, 0),
    ],
)
def test_the_data_location_names_every_door_that_company_data_can_leave_through(
    monkeypatch, provider, tracing, stays, doors
):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    if tracing:
        monkeypatch.setenv("LANGSMITH_TRACING", "true")
        monkeypatch.setenv("LANGSMITH_API_KEY", "ls-test")
    facts = where_data_goes()
    assert (
        facts["stays_local"] is stays
        and data_stays_local() is stays
        and len(facts["doors"]) == doors
    )


def run_admin_page():
    memory.create_user("root", "Root", "secret12345", "admin")
    at = AppTest.from_file(str(ROOT / "views" / "radar_admin.py"), default_timeout=30)
    at.session_state["user_id"] = "root"
    return at.run()


def test_the_admin_page_warns_when_data_leaves_and_confirms_when_it_stays(monkeypatch):
    at = run_admin_page()
    assert not at.exception, at.exception
    assert any(
        "Company data leaves this computer" in w.value and "OpenRouter" in w.value
        for w in at.warning
    )
    monkeypatch.setenv("LLM_PROVIDER", "local")
    at = run_admin_page()
    assert any("Company data stays on this computer" in s.value for s in at.success) and not any(
        "leaves this computer" in w.value for w in at.warning
    )
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "ls-test")
    assert any(
        "sent to LangSmith" in w.value for w in run_admin_page().warning
    )  # a local model is not enough while tracing is on
