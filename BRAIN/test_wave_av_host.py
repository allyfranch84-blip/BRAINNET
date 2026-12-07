"""Host lifecycle and explicit confirmation with real SQLite, simulated devices."""
import hashlib
from threading import Event, RLock
from types import SimpleNamespace
from test_wave_av_acquisition import Fixture
from test_wave_multimodal_recall import stored
from wave_av_memory import recall_acquisitions
from episode_chat_recall import ScopedEpisodeReader
from wave_av_host import capture_for_active_episode


def setup(path):
    f=Fixture()
    host=SimpleNamespace(_kernel=SimpleNamespace(_runtime_task_lock=RLock(),_runtime_tasks={}),
                         _active_workspace_chat='chat')
    cancelled=Event()
    args=dict(app=f.app,roi=(0,0,64,64),context=lambda:f.app,
              capture=f.capture,process_started=lambda pid:1.)
    def run(confirm,**overrides):
        kw=dict(default_path=path,scope_available=lambda s:s=='chat',confirm_local=confirm,
                cancelled=cancelled,visual_args=args,backend=f.backend,clock=lambda:f.now,
                wall_clock=lambda:1700000100.)
        kw.update(overrides)
        return capture_for_active_episode(host,'ep',**kw)
    return f,host,cancelled,args,run


def test_explicit_confirmation_and_scoped_storage(stored):
    f,host,cancelled,args,run=setup(stored)
    prompts=[]
    r=run(lambda request: prompts.append(request) or True)
    assert r['status']=='STORED_METADATA' and r['persisted']
    assert len(prompts)==1 and prompts[0]['episode_id']=='ep'
    assert prompts[0]['roi']==(0,0,64,64)
    assert prompts[0]['audio_source']=='WASAPI_DEFAULT_OUTPUT_MIX'
    assert prompts[0]['capture_once'] and not prompts[0]['raw_media_retained']
    assert recall_acquisitions(ScopedEpisodeReader(stored,'chat'),'chat','ep')['status']=='STORED_ACQUISITIONS'


def test_denied_or_missing_confirmation_never_captures(stored):
    f,host,cancelled,args,run=setup(stored)
    before=hashlib.sha256(stored.read_bytes()).digest()
    assert run(lambda request:False)['status']=='AUTHORIZATION_REQUIRED'
    assert run(None)['status']=='AUTHORIZATION_REQUIRED'
    assert run(lambda request:1)['status']=='AUTHORIZATION_REQUIRED'
    f.capture.assert_not_called()
    f.backend.PyAudio.assert_not_called()
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_scope_changed_while_confirming(stored):
    f,host,cancelled,args,run=setup(stored)
    def confirm(request):
        host._active_workspace_chat='private'
        return True
    assert run(confirm)['status']=='CONTEXT_CHANGED'
    f.capture.assert_not_called()


def test_active_task_rejected_before_and_after_prompt(stored):
    f,host,cancelled,args,run=setup(stored)
    host._kernel._runtime_tasks['active']=object()
    def no_prompt(request):
        raise AssertionError('should not prompt')
    assert run(no_prompt)['status']=='KERNEL_BUSY'
    host._kernel._runtime_tasks.clear()
    def confirm(request):
        host._kernel._runtime_tasks['new']=object()
        return True
    assert run(confirm)['status']=='KERNEL_BUSY'
    f.capture.assert_not_called()


def test_revoked_during_acquisition_never_persists(stored):
    f,host,cancelled,args,run=setup(stored)
    before=hashlib.sha256(stored.read_bytes()).digest()
    def revoke(frames):
        cancelled.set()
        return f.pcm(frames)
    f.stream.read.side_effect=revoke
    assert not run(lambda request:True)['persisted']
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_frozen_target_and_deadline(stored):
    f,host,cancelled,args,run=setup(stored)
    def confirm(request):
        args['roi']=(1,1,32,32)
        return True
    def delayed(roi):
        assert roi==(0,0,64,64)
        f.now+=11.
        return f.image(roi)
    f.capture.side_effect=delayed
    assert not run(confirm)['persisted']
    f.capture.assert_called_once_with((0,0,64,64))
    f.backend.PyAudio.assert_not_called()
