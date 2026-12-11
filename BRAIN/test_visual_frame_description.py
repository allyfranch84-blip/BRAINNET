import time
from threading import Event
from unittest.mock import Mock
from PIL import Image
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
from visual_frame_description import describe_frame

def budget(inferences=2):
    return SharedTaskBudget('t','BALANCED',time.monotonic()+60,Event(),ExecutionLimits(3,inferences,2,1024))

def test_vlm_gets_actual_pixels_and_uses_budget_once():
    v=Mock()
    v._consultar_visual_json.return_value={'description':'hipótese'}
    b=budget()
    report=Mock()
    r=describe_frame(v,Image.new('RGB',(1600,800),'red'),b,endpoint='http://127.0.0.1:11435/api/chat',model='fixture',valid=lambda:True,report=report,inventory=lambda **k:{'status':'MODEL_PRESENT'})
    image=v._consultar_visual_json.call_args.args[0]
    assert image.size==(768,384) and image.getpixel((0,0))==(255,0,0)
    assert r['status']=='VISUAL_HYPOTHESIS' and not r['action_authorized']
    assert b.snapshot()['inference_calls_used']==1 and b.snapshot()['visual_iterations_used']==1
    assert [call.args[0] for call in report.call_args_list]==['PROCESSING','INFERENCE_RUNNING','VISUAL_HYPOTHESIS']

def test_missing_model_remote_stale_and_insufficient_budget_do_not_infer():
    v=Mock()
    for endpoint,valid,b,status,model_status in [
        ('https://example.org/api/chat',True,budget(),'LOCAL_ENDPOINT_REQUIRED','MODEL_PRESENT'),
        ('http://localhost:11435/api/chat',False,budget(),'CONTEXT_CHANGED','MODEL_PRESENT'),
        ('http://localhost:11435/api/chat',True,budget(0),'BUDGET_INSUFFICIENT','MODEL_PRESENT'),
        ('http://localhost:11435/api/chat',True,budget(),'VISUAL_UNAVAILABLE','MODEL_MISSING')]:
        r=describe_frame(v,Image.new('RGB',(20,20)),b,endpoint=endpoint,model='fixture',valid=lambda:valid,inventory=lambda **k:{'status':model_status})
        assert r['status']==status and b.snapshot()['inference_calls_used']==0
    v._consultar_visual_json.assert_not_called()

def test_focus_changed_after_inference_discards_description():
    v=Mock()
    v._consultar_visual_json.return_value={'description':'stale pixels'}
    checks=iter([True,True,False])
    r=describe_frame(v,Image.new('RGB',(20,20)),budget(),endpoint='http://localhost:11435/api/chat',model='fixture',valid=lambda:next(checks),inventory=lambda **k:{'status':'MODEL_PRESENT'})
    assert r['status']=='CONTEXT_CHANGED' and 'description' not in r
