from unittest.mock import Mock
import pytest
from internal_browser import contextual_search_intent
from browser_discovery import generic_browser_request,discover_browsers
from cognitive_reflection import ReflectionJournal,reflection_prompt

@pytest.mark.parametrize('text',[
    'no google pesquise como funciona um armario',
    'pesquise no google como funciona um armario',
    'pesquise como funciona um armario no google'])
def test_query_excludes_engine_phrase(text):
    assert contextual_search_intent(text)==('google','como funciona um armario')

def test_discovery_only_resolved_browser_images():
    inventory={'chrome':{'tipo':'PATH','cmd':'C:/Chrome/chrome.exe'},
               'brave':{'tipo':'PATH','cmd':'C:/Brave/brave.exe'},
               'opera helper':{'tipo':'PATH','cmd':'C:/Helper/cmd.exe'}}
    result=discover_browsers(inventory,resolve=lambda e:(e['cmd'],None),default='Brave')
    assert {c['label'] for c in result['candidates']}=={'Chrome','Brave'}
    assert result['default']=='Brave'
    assert generic_browser_request('abra o navegador externo')
    assert not generic_browser_request('como abrir o navegador externo?')

def test_journal_never_grants_authority_or_stores_text():
    journal=ReflectionJournal()
    assert journal.record({'status':'EFFECT_VERIFIED'}) is None
    for _ in range(70):
        journal.record({'status':'ACTION_BLOCKED','code':'OPEN_APP_NOT_GROUNDED','reply':'private content'})
    rows=journal.recent(64)
    assert len(rows)==64
    assert not rows[0]['execution_authorized'] and not rows[0]['goal_verified']
    assert 'private content' not in reflection_prompt(rows)
    assert 'OPEN_APP_NOT_GROUNDED' in reflection_prompt(rows)


def test_local_metadata_survives_restart_without_raw_reply(tmp_path):
    path=tmp_path/'failures.sqlite3'
    journal=ReflectionJournal(path)
    row=journal.record({'status':'ACTION_BLOCKED','code':'OPEN_APP_NOT_GROUNDED','reply':'private content'},'task1')
    assert journal.persistence=='LOCAL_METADATA'
    reopened=ReflectionJournal(path)
    assert reopened.recent()[0]['id']==row['id']
    assert b'private content' not in path.read_bytes()
