"""Visual source/output composition contract, not actual browser rendering."""
import pytest
from cognitive_artifact_intent import observed_visual_source, artifact_intent


@pytest.mark.parametrize("request", [
    "faça uma representação visual do que está no navegador",
    "crie um diagrama do conteúdo atual do navegador",
    "mostre um esquema visual da estrutura da página",
    "desenhe o que está no navegador",
    "ilustre aquilo que você vê nesta aba",
])
def test_observed_browser_artifact(request):
    assert observed_visual_source(request) == "browser"
    assert artifact_intent(request).kind == "observed_visual"


@pytest.mark.parametrize("request", [
    "desenhe um círculo no navegador",
    "não faça uma representação visual do que está no navegador",
    "o que está no navegador?",
    "faça uma representação visual de engenharia de software",
    "faça uma representação visual do que está no navegador e envie a mensagem",
])
def test_no_observation_from_destination_or_unrelated_request(request):
    assert observed_visual_source(request) is None


def test_screen_source_is_not_browser_claim():
    assert observed_visual_source("faça uma representação visual do que está na tela") == "screen"
