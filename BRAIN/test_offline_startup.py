"""Offline startup: actual local Git checkout plus controlled network timeout.
No live supervisor, remote token, network or Windows service launched.
"""
import ast
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import time
import pytest
import git_startup_sync as sync


def git(path,*args):
    return subprocess.check_output(['git','-C',str(path),*args],text=True).strip()


@pytest.fixture
def checkout(tmp_path,monkeypatch):
    p=tmp_path/'repo';p.mkdir()
    git(p,'init','-b',sync.BRANCH)
    git(p,'config','user.name','Fixture')
    git(p,'config','user.email','fixture@example.invalid')
    (p/'local.txt').write_text('preserve',encoding='utf-8')
    git(p,'add','local.txt');git(p,'commit','-m','local fixture')
    # A nonexistent local remote deterministically fails without Internet.
    origin=str(tmp_path/'absent')
    git(p,'remote','add','origin',origin)
    monkeypatch.setattr(sync,'ROOT',p);monkeypatch.setattr(sync,'ORIGIN',origin)
    return p


def test_actual_git_offline_clean_and_dirty(checkout):
    before=git(checkout,'rev-parse','HEAD')
    r=sync.inspect_update(offline_fallback=True,startup_deadline=time.monotonic()+30)
    assert r['status']=='OFFLINE_LOCAL_READY' and r['local']==before
    assert r['remote'] is None and r['ahead'] is None and not r['remote_verified']
    assert git(checkout,'rev-parse','HEAD')==before
    assert sync.inspect_update()['status']=='CHECK_UNAVAILABLE'
    (checkout/'local.txt').write_text('unsaved',encoding='utf-8')
    r=sync.inspect_update(offline_fallback=True)
    assert r['status']=='LOCAL_START_PRECONDITION_FAILED'
    assert (checkout/'local.txt').read_text()=='unsaved'


def test_actual_git_wrong_branch_and_origin(checkout):
    git(checkout,'checkout','-b','other')
    assert sync.inspect_update(offline_fallback=True)['status']=='LOCAL_START_PRECONDITION_FAILED'
    git(checkout,'remote','set-url','origin','unexpected')
    assert sync.inspect_update(offline_fallback=True)['status']=='UNEXPECTED_ORIGIN'


def test_dirty_checkout_behind_keeps_changes_and_explains_block(checkout):
    remote=Path(sync.ORIGIN)
    git(checkout,'clone','--bare',str(checkout),str(remote))
    old=git(checkout,'rev-parse','HEAD')
    new=git(checkout,'commit-tree','HEAD^{tree}','-p',old,'-m','remote update')
    git(checkout,'push','origin',new+':refs/heads/'+sync.BRANCH)
    (checkout/'local.txt').write_text('local work')
    result=sync.inspect_update(reviewed_sha=new)
    assert result['reason']=='LOCAL_CHANGES_BLOCK_UPDATE'
    assert result['dirty'] and result['behind']==1 and result['local']==old
    assert (checkout/'local.txt').read_text()=='local work'
    assert 'local.txt' not in str(result)


def test_shared_deadline_fetch_budget(checkout,monkeypatch):
    actual=subprocess.run; calls=[]
    def run(args,**kwargs):
        if 'fetch' in args:
            calls.append(kwargs['timeout'])
            assert 'stdout' in kwargs and 'stderr' in kwargs
            raise subprocess.TimeoutExpired(args,kwargs['timeout'])
        return actual(args,**kwargs)
    monkeypatch.setattr(sync.subprocess,'run',run)
    deadline=time.monotonic()+2
    r=sync.inspect_update(offline_fallback=True,startup_deadline=deadline)
    assert r['status']=='OFFLINE_LOCAL_READY'
    assert len(calls)==1 and 0<calls[0]<=2
    r=sync.inspect_update(offline_fallback=True,startup_deadline=time.monotonic()-1)
    assert r['status']=='OFFLINE_LOCAL_READY' and len(calls)==1


@pytest.mark.parametrize('automatic',[False,True])
def test_real_start_method_offline_launches_under_supervisor(tmp_path,monkeypatch,automatic):
    """Compile real start method; injected process and service boundary."""
    tree=ast.parse(Path(__file__).with_name('experimental_lifecycle.py').read_text(encoding='utf-8'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ExperimentalLifecycle')
    method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='start')
    sync_method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_sync_startup')
    sha='a'*40;observed=[]
    def inspect(**kwargs):
        assert kwargs['offline_fallback'] is True
        assert 0<kwargs['startup_deadline']-time.monotonic()<=30
        return dict(status='OFFLINE_LOCAL_READY',branch=sync.BRANCH,local=sha,
                    remote=None,ahead=None,behind=None,dirty=False)
    def launch(*args,**kwargs):
        observed.append((args,kwargs))
        return SimpleNamespace(pid=123,poll=lambda:None)
    monkeypatch.setenv('BRAINNET_SUPERVISOR_TOKEN','x'*32)
    import sys,logging,threading
    stable=tmp_path/'stable'
    monkeypatch.setenv('LOCALAPPDATA',str(stable))
    monkeypatch.delenv('BRAINNET_UI_CONCEPT_SCHEMA_PATH',raising=False)
    env=dict(Path=Path,psutil=SimpleNamespace(process_iter=lambda _:[]),os=os,
             time=time,inspect_update=inspect,automatic_updates_enabled=lambda:automatic,
             approved_update_sha=lambda:None,BRANCH=sync.BRANCH,ROOT=tmp_path,
             SCRIPT=tmp_path/'BRAINNET.py',subprocess=SimpleNamespace(check_output=lambda *a,**k:sha,Popen=launch),
             sys=sys,logging=logging,threading=threading)
    exec(compile(ast.Module(body=[method,sync_method],type_ignores=[]),'startup_fixture','exec'),env)
    h=SimpleNamespace(status=lambda:{'status':'STOPPED'},services=None,
                      evaluation_archive_path=None,scratch=tmp_path,controller_version=sha,initial_sync=False)
    h._sync_startup=lambda deadline:env['_sync_startup'](h,deadline)
    r=env['start'](h)
    assert r['git']['status']=='OFFLINE_LOCAL_READY'
    assert len(observed)==1 and h.version==sha
    assert observed[0][1]['env']['BRAINNET_CONTROL_ENABLED']=='0'
    assert observed[0][1]['env']['BRAINNET_MINIMAL']=='1'
    assert observed[0][1]['env']['LOCALAPPDATA']==str(tmp_path)
    assert observed[0][1]['env']['BRAINNET_UI_CONCEPT_SCHEMA_PATH']==str(stable/'BRAINNET'/'ui_concept_schemas_v1.json')
