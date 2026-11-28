from __future__ import annotations

import pytest
import yaml

from app.case.loader import CaseLoadError, load_case, load_cases
from app.case.models import OPEN, SMALLTALK
from app.config import ConfigError, load_settings
from app.engine.types import HistoryTurn
from app.llm.mock_components import KeywordClassifier
from tests.conftest import CASE_FILE, PERSONA_FILE


def test_case_is_consistent(case):
    assert len(case.facts) >= 40
    assert {p.id for p in case.personas} == {
        "downplayer", "anxious", "skeptic", "embarrassed", "impatient"
    }
    # The smoking scenario facts are separate atomic facts.
    assert {f.id for f in case.facts_in_group("smoking")} >= {
        "smoking_status",
        "smoking_amount",
        "smoking_duration",
    }


def _write_variant(tmp_path, mutate):
    raw = yaml.safe_load(CASE_FILE.read_text())
    mutate(raw)
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(raw))
    return path


DOWN = "persona_overrides"


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda r: r["facts"][0].update(topic="nope.topic"), "unknown subtopic"),
        (lambda r: r["facts"][1].update(requires=["ghost"]), "requires unknown fact"),
        (lambda r: r[DOWN]["downplayer"]["level_overrides"].update(ghost="L1"), "overrides unknown"),
        (lambda r: r[DOWN].update(ghost={}), "unknown personas"),
        (lambda r: r.update(personas=[]), "persona_overrides here"),
        (lambda r: r["facts"].append(dict(r["facts"][0])), "duplicate fact id"),
        (lambda r: r[DOWN]["downplayer"]["lay_overrides"].update(ghost="x"), "rephrases unknown"),
    ],
)
def test_invalid_case_is_rejected(tmp_path, library, mutate, message):
    with pytest.raises(CaseLoadError, match=message):
        load_case(_write_variant(tmp_path, mutate), library)


def test_load_cases_errors(tmp_path):
    with pytest.raises(CaseLoadError, match="No case files"):
        load_cases(tmp_path, PERSONA_FILE)
    (tmp_path / "x.yaml").write_text("- just a list")
    with pytest.raises(CaseLoadError, match="mapping"):
        load_cases(tmp_path, PERSONA_FILE)


def test_all_shipped_cases_load():
    cases = load_cases(CASE_FILE.parent, PERSONA_FILE)
    assert set(cases) == {"stable_angina_01", "migraine_01", "type2_diabetes_01"}
    for c in cases.values():
        assert len(c.personas) == 5
        assert all(1 <= f.weight <= 3 for f in c.facts)


@pytest.mark.parametrize(
    "content, message",
    [
        ("personas: []", "defines no personas"),
        ("personas:\n  - {id: a, label: a, summary: s, style: [x], deflection: d}\n"
         "  - {id: a, label: b, summary: s, style: [x], deflection: d}", "Duplicate persona"),
        ("personas:\n  - {id: a, label: a, summary: s, style: [x], deflection: d, "
         "signal_weights: {flattery: [1, 1]}}", "invalid"),
        ("personas:\n  - {id: a, label: a, summary: s, style: [x], deflection: d, "
         "initial_trust: [80, 20]}", "invalid"),
    ],
)
def test_persona_library_validation(tmp_path, content, message):
    from app.case.loader import load_persona_library

    path = tmp_path / "p.yaml"
    path.write_text(content)
    with pytest.raises(CaseLoadError, match=message):
        load_persona_library(path)


@pytest.mark.parametrize(
    "utterance, expected",
    [
        ("What brings you in today?", {OPEN}),
        ("Hello, nice to meet you", {SMALLTALK}),
        ("Do you smoke?", {"smoking.status"}),
        ("How many cigarettes on a typical day?", {"smoking.amount"}),
        ("Does it spread anywhere?", {"pain.radiation"}),
        ("Do you take any medication?", {"meds"}),
    ],
)
async def test_keyword_classifier(case, utterance, expected):
    result = await KeywordClassifier().classify(case, utterance, ())
    assert set(result.topics) == expected


async def test_keyword_classifier_resolves_reference_from_previous_question(case):
    history = (HistoryTurn(student="Do you smoke?", patient="Now and then."),)
    result = await KeywordClassifier().classify(case, "How many a day?", history)
    assert result.topics == ("smoking.amount",)


_PROVIDER_VARS = (
    "LLM_MODE", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL",
    "DEEPSEEK_MODEL_CLASSIFIER", "DEEPSEEK_MODEL_GENERATOR", "DEEPSEEK_MODEL_VERIFIER",
    "MODEL_CLASSIFIER", "MODEL_GENERATOR", "MODEL_VERIFIER", "HISTORY_TURNS",
)


@pytest.fixture
def clean_env(monkeypatch):
    for name in _PROVIDER_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_settings_validation(clean_env):
    clean_env.setenv("LLM_MODE", "openai")
    with pytest.raises(ConfigError, match="requires OPENAI_API_KEY"):
        load_settings(env_file=None)
    clean_env.setenv("LLM_MODE", "deepseek")
    with pytest.raises(ConfigError, match="requires DEEPSEEK_API_KEY"):
        load_settings(env_file=None)
    clean_env.setenv("LLM_MODE", "banana")
    with pytest.raises(ConfigError, match="LLM_MODE"):
        load_settings(env_file=None)
    clean_env.setenv("LLM_MODE", "mock")
    clean_env.setenv("HISTORY_TURNS", "abc")
    with pytest.raises(ConfigError, match="HISTORY_TURNS"):
        load_settings(env_file=None)
    clean_env.setenv("HISTORY_TURNS", "4")
    assert load_settings(env_file=None).history_turns == 4


def test_mode_auto_selection(clean_env):
    assert load_settings(env_file=None).llm_mode == "mock"
    clean_env.setenv("DEEPSEEK_API_KEY", "ds-test")
    assert load_settings(env_file=None).llm_mode == "deepseek"
    clean_env.setenv("OPENAI_API_KEY", "sk-test")
    assert load_settings(env_file=None).llm_mode == "openai"  # OpenAI wins when both exist


def test_deepseek_defaults_and_overrides(clean_env):
    clean_env.setenv("LLM_MODE", "deepseek")
    clean_env.setenv("DEEPSEEK_API_KEY", "ds-test")
    clean_env.setenv("MODEL_GENERATOR", "gpt-4.1")  # OpenAI vars must not leak into DeepSeek
    p = load_settings(env_file=None).provider
    assert p.base_url == "https://api.deepseek.com"
    assert p.structured_output == "json_object"
    assert (p.model_classifier, p.model_generator, p.model_verifier) == ("deepseek-flash",) * 3
    clean_env.setenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
    clean_env.setenv("DEEPSEEK_MODEL_CLASSIFIER", "deepseek-flash")
    p = load_settings(env_file=None).provider
    assert p.model_classifier == "deepseek-flash"
    assert p.model_generator == "deepseek-v4-pro"


def test_build_components_for_deepseek(clean_env):
    from app.main import build_components

    clean_env.setenv("LLM_MODE", "deepseek")
    clean_env.setenv("DEEPSEEK_API_KEY", "ds-test")
    comps = build_components(load_settings(env_file=None))
    assert comps.generator._llm._mode == "json_object"  # type: ignore[attr-defined]
    assert str(comps.generator._llm._client.base_url).startswith("https://api.deepseek.com")  # type: ignore[attr-defined]


async def test_check_llm_mock_mode_needs_no_network(clean_env, capsys):
    from app import check_llm

    clean_env.setattr(check_llm, "load_settings", lambda: load_settings(env_file=None))
    assert await check_llm.main() == 0
    assert "Mock mode" in capsys.readouterr().out


async def test_check_llm_reports_config_error(clean_env, capsys):
    from app import check_llm

    clean_env.setenv("LLM_MODE", "deepseek")
    clean_env.setattr(check_llm, "load_settings", lambda: load_settings(env_file=None))
    assert await check_llm.main() == 2
    assert "DEEPSEEK_API_KEY" in capsys.readouterr().out
