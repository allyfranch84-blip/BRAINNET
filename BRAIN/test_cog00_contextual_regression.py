"""COG-00a: focused contract regressions, not an end-to-end browser test."""
import json
from types import SimpleNamespace

import pytest
import intent_translation
from browser_task_plan import deliberate


def proposal(effect, kind, target=""):
    return json.dumps({"effect": effect, "kind": kind, "target": target})


@pytest.mark.parametrize("text,target", [
    ("o que está escrito", "está escrito"),
    ("o que etá no navegador?", "navegador"),
    ("qual é o conteúdo desta página", "conteúdo"),
])
def test_question_cannot_become_search(text, target):
    decision, code = intent_translation.parse(proposal("search", "digital", target), text)
    assert decision is None
    assert code == "QUESTION_EFFECT_UNCONFIRMED"


def test_read_and_material_are_nonoperational_contracts():
    observed, code = intent_translation.parse(proposal("observe", "digital"), "o que está escrito")
    assert code == "TRANSLATED" and observed["effect"] == "observe"
    material, code = intent_translation.parse(proposal("material", "none"), "Uma função recebe entradas.")
    assert code == "TRANSLATED" and material["effect"] == "material"
    assert intent_translation.parse(proposal("observe", "digital", "página"), "leia a página")[0] is None
    assert intent_translation.parse(proposal("material", "digital"), "Uma função recebe entradas.")[0] is None


def test_explicit_search_still_literal():
    decision, code = intent_translation.parse(proposal("search", "digital", "engenharia de softwere"),
                                             "pesquise engenharia de softwere")
    assert code == "TRANSLATED"
    assert decision["target"] == "engenharia de softwere"


def test_contextual_question_reconsidered_without_navigation(monkeypatch):
    calls = []
    def translate(bridge, text, budget, context, **kwargs):
        calls.append(kwargs)
        if not kwargs.get("read_only"):
            return None, {"code": "QUESTION_EFFECT_UNCONFIRMED"}
        return {"effect": "observe", "kind": "digital", "target": ""}, {"code": "TRANSLATED"}
    monkeypatch.setattr(intent_translation, "translate", translate)
    ctx = {"kind": "NATIVE_TAB", "status": "LOADED", "tab_id": "fixture", "url": "https://example.invalid/"}
    def read(text, **kwargs):
        assert kwargs["semantic_context"] == ctx and kwargs["extractive_only"] is True
        return {"status": "OBSERVED", "reply": "Texto da fixture", "dispatched": False}
    bridge = SimpleNamespace(_read_contextual_browser=read)
    result = deliberate(bridge, "o que etá no navegador?", SimpleNamespace(check_active=lambda: None), ctx)
    assert len(calls) == 2 and calls[1]["read_only"]
    assert result["status"] == "OBSERVED" and result["dispatched"] is False
    assert result["intent_translation"]["first_pass"]["code"] == "QUESTION_EFFECT_UNCONFIRMED"
    assert not hasattr(bridge, "_browser_task_plan")


def test_material_never_proposes_web_plan(monkeypatch):
    monkeypatch.setattr(intent_translation, "translate", lambda *a, **k:
        ({"effect": "material", "kind": "none", "target": ""}, {"code": "TRANSLATED"}))
    bridge = SimpleNamespace()
    result = deliberate(bridge, "Uma função recebe entradas.", SimpleNamespace(check_active=lambda: None),
                        answer=lambda: {"status": "CONVERSATION", "reply": "Material recebido", "dispatched": False})
    assert result["supplied_material"] and result["semantic_learning_blocked"]
    assert not hasattr(bridge, "_browser_task_plan")


def test_observation_without_page_does_not_invent_contents(monkeypatch):
    monkeypatch.setattr(intent_translation, "translate", lambda *a, **k:
        ({"effect": "observe", "kind": "digital", "target": ""}, {"code": "TRANSLATED"}))
    result = deliberate(SimpleNamespace(), "o que está escrito", SimpleNamespace(check_active=lambda: None))
    assert result["status"] == "PERCEPTION_INCOMPLETE" and result["dispatched"] is False
