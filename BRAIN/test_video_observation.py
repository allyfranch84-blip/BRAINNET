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
