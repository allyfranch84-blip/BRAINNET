from cognitive_artifact_intent import artifact_intent
from visual_data_sources import query_plan
from visual_scene import is_explanatory_visual

def test_visual_creation_forms():
    for text in ('faça uma paisagem','faça uma representação visual de neurônio','faça um diagrama complexo da brainnet'):
        assert is_explanatory_visual(text)
        assert artifact_intent(text).kind=='conceptual_visual'
    assert artifact_intent('faça uma foto realista de uma paisagem').kind=='image'
    assert artifact_intent('crie uma imagem de uma paisagem').kind=='image'

def test_explicit_current_year_is_allowed_but_future_is_not():
    plan=query_plan('crie um gráfico da inflação do brasil entre 2020 e 2026',year=2026)
    assert plan['country']=='BRA'
    assert plan['indicator']=='FP.CPI.TOTL.ZG'
    assert (plan['first'],plan['last'])==(2020,2026)
    assert query_plan('crie um gráfico da inflação do brasil entre 2020 e 2027',year=2026) is None
