import json
import pytest
from browser_dom_adapter import parse_observation, observation_summary, observation_page, MAX_TEXT

URL='https://example.org/article'

def doc(blocks,**kwargs):
    return parse_observation(json.dumps({'url':URL,'title':'Artigo','blocks':blocks,'links':[],**kwargs}),URL)

def block(text,section='Introdução',kind='text'):
    return {'text':text,'section':section,'kind':kind}

def test_long_document_and_search_beyond_preview():
    obs=doc([block('a'*2000) for _ in range(12)]+[block('Código de identificação 9183','Conclusão')])
    assert obs['char_count']>24000 and '9183' not in obs['text_excerpt']
    result=observation_page(obs,'CODIGO')
    assert result['matches']==1 and result['blocks'][0]['id']==13
    assert result['sections']==['Introdução','Conclusão']

def test_summary_never_sends_bulk_document_in_poll():
    obs=doc([block('abc')])
    summary=observation_summary(obs)
    assert summary['char_count']==3 and summary['block_count']==1
    assert not {'blocks','links','text_excerpt','sections'}&summary.keys()

def test_bounds_and_truncation():
    obs=doc([block('x'*2000) for _ in range(90)])
    assert obs['char_count']==MAX_TEXT and obs['truncated']
    assert len(obs['blocks'])==60

def test_pagination_and_section_filter():
    obs=doc([block(str(i),'A') for i in range(13)]+[block('end','B')])
    result=observation_page(obs,section='A',page=1)
    assert result['pages']==3 and len(result['blocks'])==6 and result['blocks'][0]['id']==7
    assert observation_page(obs,'absent')['matches']==0

def test_invalid_filter_and_changed_url():
    obs=doc([block('content')])
    with pytest.raises(ValueError):observation_page(obs,page=-1)
    with pytest.raises(ValueError):parse_observation(json.dumps({'url':URL,'title':'a','blocks':[]}), 'https://example.org/other')

def test_empty_and_malformed_are_distinguished():
    assert doc([])['status']=='EMPTY'
    with pytest.raises(ValueError):doc([{'text':'a'}])
