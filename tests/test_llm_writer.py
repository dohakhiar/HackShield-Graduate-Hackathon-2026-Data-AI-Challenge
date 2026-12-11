"""LLM explanation through LiteLLM: valid output kept, invented citation rejected, outage tolerated."""
import sys
import types

import pytest

from vericlaim.pipeline import run_claim


def fake_litellm(content):
    msg = types.SimpleNamespace(content=content)
    resp = types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)],
                                 usage=types.SimpleNamespace(prompt_tokens=120, completion_tokens=40))
    mod = types.ModuleType("litellm")
    mod.completion = lambda **kw: resp
    return mod


@pytest.fixture
def litellm_env(monkeypatch):
    monkeypatch.setenv("VERICLAIM_LLM", "litellm")
    return monkeypatch


def test_litellm_explanation_is_used_when_citations_are_valid(litellm_env):
    litellm_env.setitem(sys.modules, "litellm", fake_litellm(
        '{"explanation": "Collision couverte [C-01], franchise deduite [C-05] [ev-pdf-estimate-amount]."}'))
    res = run_claim("CLM-SYN-001")
    assert res["explanation_source"].startswith("llm:ollama/")
    assert "[C-05]" in res["decision"]["explanation"]
    assert res["llm_usage"]["prompt_tokens"] == 120


def test_litellm_invented_citation_falls_back_to_template(litellm_env):
    litellm_env.setitem(sys.modules, "litellm", fake_litellm('{"explanation": "Couvert selon [ev-fausse-preuve]."}'))
    res = run_claim("CLM-SYN-001")
    assert res["explanation_source"] == "template"
    assert any("llm_output_rejected" in r for r in res["rejected_outputs"])
    assert res["decision"]["route"] == "automatic"  # the decision itself never depends on the LLM


def test_litellm_outage_does_not_break_the_pipeline(litellm_env):
    mod = types.ModuleType("litellm")

    def boom(**kw):
        raise ConnectionError("service down")

    mod.completion = boom
    litellm_env.setitem(sys.modules, "litellm", mod)
    res = run_claim("CLM-SYN-003")
    assert res["explanation_source"] == "template" and res["decision"]["route"] == "fraud_review"
