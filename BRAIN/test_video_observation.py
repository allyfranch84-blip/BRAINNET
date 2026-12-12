import pytest
from moac_conceptual_memory import ConceptualIndex
from video_observation import video_note, sample
from types import SimpleNamespace


def test_video_note_private_reopen_and_delete(tmp_path):
    path = tmp_path / "memory.db"
    vid = "jNQXAC9IVRw"
    for _ in range(2):
        assert video_note(ConceptualIndex(path), "one", vid, "fala incerta") == ["fala incerta"]
    assert video_note(ConceptualIndex(path), "two", vid) == []
    assert video_note(ConceptualIndex(path), "one", "aqz-KE-bpKQ") == []
    with pytest.raises(ValueError):
        video_note(ConceptualIndex(path), "semantic-public", vid, "injetado")
    ConceptualIndex(path).delete_scope("one")
    assert video_note(ConceptualIndex(path), "one", vid) == []


def test_video_sample_refuses_other_sites_and_stale_scope():
    core = SimpleNamespace(Source="https://www.youtube.com.invalid/watch?v=x")
    control = SimpleNamespace(Visible=True, CoreWebView2=core)
    row = dict(control=control, status="LOADED", ready=True, generation=1)
    host = SimpleNamespace(active="a", tabs={"a":row})
    args = dict(authorized=True, session="a"*36, generation=1, url=core.Source)
    assert sample(host,"a",args)["status"] == "TARGET_CHANGED"
    args["url"] = core.Source = "https://www.youtube.com/watch?v=x"
    for override in (dict(authorized=False),dict(generation=2),dict(session="'"+("a"*35))):
        assert sample(host,"a",{**args,**override})["status"] == "TARGET_CHANGED"
    host.active="b"
    assert sample(host,"a",args)["status"] == "TARGET_CHANGED"


def test_temporal_filter_scope_and_expiry(monkeypatch):
    import json
    import video_observation as av
    clock = [100.]
    monkeypatch.setattr(av, 'time', SimpleNamespace(monotonic=lambda:clock[0]))
    url = 'https://www.youtube.com/watch?v=jNQXAC9IVRw'
    task = SimpleNamespace(IsCompleted=True, IsFaulted=False, IsCanceled=False)
    core = SimpleNamespace(Source=url, ExecuteScriptAsync=lambda _:task)
    row = dict(control=SimpleNamespace(Visible=True,CoreWebView2=core),
               ready=True, generation=1, status='LOADED')
    host = SimpleNamespace(active='a', tabs={'a':row})
    args = dict(authorized=True,session='1'*36,url=url,generation=1,infer=True,audio=True)

    def frame(at,level):
        task.Result=json.dumps(dict(status='FRAME',at=at,pixels=[level]*384,
                                    jpeg='frame',caption='private',audioStatus='running'))
        assert sample(host,'a',args)['status']=='PENDING'
        clock[0]+=0.1
        return sample(host,'a',args)

    assert frame(0,0)['jpeg']
    assert not frame(1,3)['jpeg']
    assert not frame(2,6)['jpeg']
    assert frame(3,9)['jpeg']  # drift relative to the last forwarded image
    assert av.current_signal(host)=={'status':'STABLE','audio':'NOT_OBSERVED'}
    for i in range(4,28):
        assert not frame(i,9)['jpeg']
    assert frame(28,9)['jpeg']
    assert frame(29,200)['jpeg']
    assert av.current_signal(host)['status']=='CHANGED'
    args.update(question=True)
    assert frame(30,200)['jpeg']
    args.update(question=False)
    assert not frame(31,200)['jpeg']
    assert av.current_signal(host)['status']=='STABLE'
    clock[0]+=5
    assert av.current_signal(host)['status']=='STALE'
    assert frame(1,200)['jpeg']  # seek
    sample(host,'a',dict(args,stop=True))
    assert av.current_signal(host)['status']=='IDLE'
    assert not any(k.startswith('video_') for k in row)


def test_block_oversized_or_invalid_question_before_inference():
    from video_observation import describe
    for question,context in [('x'*401,''),('?', 'x'*801),(None,''),('a\x00b','')]:
        assert describe('',question,context)['status']=='INVALID_QUESTION'
