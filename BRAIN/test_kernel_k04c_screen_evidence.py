"""K04c: real readout logic over synthetic pixels, no physical capture."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import pytest
from foveal_readout import sample_visible_text,deduplicate_fragments,screen_evidence,format_readout
from browser_context_read import interpretation_prompt,parse_interpretation

RECT=(1920,0,3520,900)
def vision():
    return NS(capture_screen_region=Mock(return_value=Image.new('RGB',(1600,900))),
              extrair_texto_e_coordenadas=Mock(return_value=[{'texto':'Mensagem','x':5,'y':5,'w':100,'h':20,'confianca':.99}]))

def run(v,**kw):
    return sample_visible_text(v,RECT,revalidate=kw.pop('revalidate',lambda:True),authorized=True,**kw)

def test_single_frame_and_bounded_ocr():
    v=vision();r=run(v)
    v.capture_screen_region.assert_called_once_with(RECT)
    assert r['frame_count']==1 and r['pixels']==1600*900
    assert r['ocr_calls']==8 and r['regions']==8
    assert r['ocr_pixels']==8*960*400
    assert 0<r['coverage_percent']<=100
    assert all(1920<=x['rect'][0]<x['rect'][2]<=3520 for x in r['rows'])
    assert r['action_authorized'] is False
    assert 'um quadro' in format_readout('DISPLAY2',r)

def fragment(text,box,edge=False,confidence=.9):
    return {'text':text,'rect':box,'x':box[0],'y':box[1],'edge_clipped':edge,'confidence':confidence}

def test_duplicate_and_partial_line_not_synthesized():
    a=fragment('Pergunte ao ChatGPT',(100,20,260,42))
    b=fragment('Pergunte aoChatGPT',(102,20,259,42),True)
    c=fragment('gunte ao ChatGPT',(127,20,260,42),True)
    d=fragment('Pergunte ao ChatGPT',(100,120,260,142))
    assert deduplicate_fragments([b,c,d,a])==[a,d]

def test_conflicting_text_not_silently_corrected():
    a=fragment('Enviar mensagem',(100,20,240,42))
    b=fragment('Editar mensagem',(100,20,240,42))
    assert len(deduplicate_fragments([a,b]))==2

def test_context_change_discards_frame_evidence():
    v=vision();checks=iter([True,True,True,False])
    r=run(v,revalidate=lambda:next(checks))
    assert r['status']=='TARGET_CHANGED' and r['rows']==[]
    assert r['reason']=='CONTEXT_CHANGED_DURING_OCR'
    assert screen_evidence(r) is None

def test_cancelled_before_capture():
    v=vision();r=run(v,cancelled=lambda:True)
    assert r['status']=='CANCELLED'
    v.capture_screen_region.assert_not_called()

def test_oversized_frame_not_captured():
    v=vision()
    r=sample_visible_text(v,(0,0,5000,5000),revalidate=lambda:True,authorized=True)
    assert r['reason']=='FRAME_AREA_LIMIT'
    v.capture_screen_region.assert_not_called()

def test_read_only_semantic_contract():
    e=screen_evidence(run(vision()))
    assert e['source']=='OCR_MONITOR' and not e['window_attribution_verified']
    prompt=interpretation_prompt('O que está na tela?',e)
    assert 'não atribua fragmentos a uma janela' in prompt and 'Mensagem' in prompt
    good='{"answer":"Há texto de mensagem visível.","situation":"other","evidence_ids":["1"]}'
    assert parse_interpretation(good,e)['evidence_ids']==['1']
    assert parse_interpretation(good.replace('"1"','"999"'),e) is None

def test_invalid_authorization_no_capture():
    v=vision()
    with pytest.raises(PermissionError):sample_visible_text(v,RECT,revalidate=lambda:True)
    v.capture_screen_region.assert_not_called()


@pytest.mark.parametrize('case',['valid','invented_id','truncated','context_changed','invalid_capture'])
def test_kernel_read_only_interpretation_consumes_real_sample(monkeypatch,case):
    import time
    from threading import Event
    import adaptive_resource_controller
    import perceptual_present
    from test_kernel_k04_surface_routing import bridge_methods,make_bridge,snapshot
    b=make_bridge(snapshot());ns,shell=bridge_methods()
    binding={'hwnd':7,'pid':8,'device':'DISPLAY1','number':1,'rect':(0,0,800,600)}
    live=Mock(return_value=binding)
    if case=='context_changed':live.side_effect=[binding,{**binding,'hwnd':9}]
    monkeypatch.setattr(perceptual_present,'read_foreground_display',live)
    sample=run(vision())
    if case=='invalid_capture':sample={**sample,'status':'TARGET_CHANGED','rows':[]}
    b._read_visible_content.return_value={'status':sample['status'],'reply':'Amostra OCR','visual_sample':sample}
    answer='{"answer":"Mensagem observada.","situation":"other","evidence_ids":["1"]}'
    if case=='invented_id':answer=answer.replace('"1"','"99"')
    b._budgeted_conversation=Mock(return_value=NS(text=answer,finish_reason='length' if case=='truncated' else 'stop'))
    budget=NS(cancellation_event=Event(),deadline_monotonic=time.monotonic()+60,check_active=Mock())
    token=adaptive_resource_controller.current_task_budget.set(budget)
    try:out=ns['_read_situated_interface'](b,'O que está na tela?')
    finally:adaptive_resource_controller.current_task_budget.reset(token)
    assert not out['dispatched'] and not out['goal_verified']
    if case=='invalid_capture':
        b._budgeted_conversation.assert_not_called()
        assert 'screen_interpretation' not in out
    else:
        b._budgeted_conversation.assert_called_once()
        status={'valid':'HYPOTHESIS','invented_id':'INVALID_ANNOTATION','truncated':'TRUNCATED','context_changed':'CONTEXT_CHANGED'}[case]
        assert out['screen_interpretation']['status']==status
        assert ('Mensagem observada.' in out['reply'])==(case=='valid')
        if case=='valid':assert out['screen_interpretation']['evidence_refs'][0]['rect'] is not None


@pytest.mark.parametrize('expired',[False,True])
def test_capture_completion_checks_before_features(expired):
    v=vision(); state={'cancelled':False,'time':10.}
    def capture(rect):
        if expired:state['time']=12.
        else:state['cancelled']=True
        return Image.new('RGB',(1600,900))
    v.capture_screen_region.side_effect=capture
    cb=Mock(return_value=True)
    r=run(v,on_frame=cb,frame_only=True,clock=lambda:state['time'],
          deadline_seconds=1,cancelled=lambda:state['cancelled'])
    assert r['status']==('BUDGET_EXHAUSTED' if expired else 'CANCELLED') and not r['rows']
    cb.assert_not_called()
    v.extrair_texto_e_coordenadas.assert_not_called()


def test_feature_callback_context_change_never_falls_back_to_ocr():
    v=vision(); state={'valid':True}
    def features(frame):
        state['valid']=False
        return False
    r=run(v,on_frame=features,revalidate=lambda:state['valid'],preserve_historical=True)
    assert r['status']=='TARGET_CHANGED' and not r['rows']
    v.extrair_texto_e_coordenadas.assert_not_called()


@pytest.mark.parametrize('failure',[False,True])
def test_final_ocr_over_deadline_never_delivers_rows(failure):
    v=vision(); now=[10.]
    def ocr(image):
        now[0]=12.
        if failure:raise RuntimeError('fixture')
        return [{'texto':'private fixture','x':5,'y':5,'w':100,'h':20,'confianca':.99}]
    v.extrair_texto_e_coordenadas.side_effect=ocr
    r=run(v,clock=lambda:now[0],deadline_seconds=1,max_regions=1)
    assert r['status']=='BUDGET_EXHAUSTED' and r['rows']==[]
    assert screen_evidence(r) is None and r['ocr_calls']==1


def test_ocr_invalid_result_after_revocation_never_returns_partial():
    v=vision(); state={'cancelled':False}
    def ocr(image):
        if v.extrair_texto_e_coordenadas.call_count==1:
            return [{'texto':'fixture','x':5,'y':5,'w':100,'h':20,'confianca':.99}]
        state['cancelled']=True
        return None
    v.extrair_texto_e_coordenadas.side_effect=ocr
    r=run(v,cancelled=lambda:state['cancelled'],max_regions=2)
    assert r['status']=='CANCELLED' and not r['rows']


@pytest.mark.parametrize('failure',[False,True])
def test_deadline_preserves_only_previously_completed_valid_tile(failure):
    v=vision(); now=[10.]
    def ocr(image):
        if v.extrair_texto_e_coordenadas.call_count == 1:
            return [{'texto':'completed','x':5,'y':5,'w':100,'h':20,'confianca':.99}]
        now[0]=12.
        if failure:raise RuntimeError('fixture')
        return [{'texto':'late','x':5,'y':5,'w':100,'h':20,'confianca':.99}]
    v.extrair_texto_e_coordenadas.side_effect=ocr
    r=run(v,clock=lambda:now[0],deadline_seconds=1,max_regions=2)
    assert r['status']=='PARTIAL' and r['reason']=='OCR_DEADLINE'
    assert r['regions']==1 and r['ocr_calls']==2
    assert [row['text'] for row in r['rows']]==['completed']
    assert screen_evidence(r)['action_authorized'] is False


def test_deadline_and_context_change_do_not_deliver_current_rows():
    v=vision(); state={'time':10.,'valid':True}
    def ocr(image):
        if v.extrair_texto_e_coordenadas.call_count==2:
            state.update(time=12.,valid=False)
        return [{'texto':'fixture','x':5,'y':5,'w':100,'h':20,'confianca':.99}]
    v.extrair_texto_e_coordenadas.side_effect=ocr
    r=run(v,clock=lambda:state['time'],deadline_seconds=1,max_regions=2,
          revalidate=lambda:state['valid'])
    assert r['status']=='TARGET_CHANGED' and not r['rows']
    assert screen_evidence(r) is None
