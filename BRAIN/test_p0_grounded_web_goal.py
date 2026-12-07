"""Regression for literal web goals being intercepted by model routing."""
import pytest
from browser_task_plan import grounded_fast_path
from browser_goal_planner import identify_goal


@pytest.mark.parametrize("utterance,url", [
    ("abra https://gemini.google.com", "https://gemini.google.com/"),
    ("acesse https://www.python.org/downloads/", "https://www.python.org/downloads/"),
    ("abra docs.python.org", "https://docs.python.org/"),
    ("abra o google", "https://www.google.com/"),
])
def test_grounded_goal_reaches_existing_navigation(utterance, url):
    assert identify_goal(utterance).url == url
    assert grounded_fast_path(utterance) is True


def test_invalid_public_url_reaches_validation_not_model():
    request = "abra https://service.internal"
    with pytest.raises(ValueError):
        identify_goal(request)
    assert grounded_fast_path(request) is True


@pytest.mark.parametrize("utterance", [
    "não abra https://gemini.google.com",
    "explique como abrir https://gemini.google.com",
    "abra https://gemini.google.com e envie uma mensagem",
    "abra o gemini",
])
def test_non_grounded_request_is_not_direct_navigation(utterance):
    assert identify_goal(utterance) is None


def test_explicit_discovery_not_confused_with_loaded_destination():
    request = "abra o site do observatório"
    assert identify_goal(request).kind == "discover"
    assert grounded_fast_path(request) is True
