"""Real acquisition functions with fake devices; no native screen/audio access."""
from unittest.mock import MagicMock
from PIL import Image
from wave_av_acquisition import acquire_pair


class Fixture:
    def __init__(self):
        self.reader=MagicMock()
        self.reader.get_episodic_node.return_value={'node_id':'ep','session_id':'chat','context':'ordinary'}
        self.permission=True
        self.now=10.
        self.birth=1.
        self.app={'hwnd':7,'pid':8,'process_started':1.,'window_rect':(0,0,64,64)}
        self.capture=MagicMock(side_effect=self.image)
        self.backend=MagicMock()
        audio=self.backend.PyAudio.return_value.__enter__.return_value
        audio.get_default_wasapi_loopback.return_value={'index':3,'defaultSampleRate':8000,
            'maxInputChannels':2,'isLoopbackDevice':True}
        self.stream_manager=audio.open.return_value
        self.stream=self.stream_manager.__enter__.return_value
        self.stream.get_read_available.return_value=800
        self.stream.read.side_effect=self.pcm

    def image(self,roi):
        self.now+=.02
        return Image.new('RGB',(64,64))

    def pcm(self,frames):
        self.now+=.01
        return b'\x00'*3200

    def run(self):
        return acquire_pair(self.reader,'chat','ep',authorized=lambda:self.permission,
            visual_args=dict(app=self.app,roi=(0,0,64,64),context=lambda:self.app,
                             capture=self.capture,process_started=lambda pid:self.birth),
            backend=self.backend,clock=lambda:self.now)


def test_pair_has_distinct_host_intervals_not_sensor_sync():
    f=Fixture();r=f.run()
    assert r['status']=='HOST_PAIR_OBSERVED' and r['episode_linked']
    v,a=r['events']
    assert v['source']=='visual_roi' and a['source']=='audio_output'
    assert v['started']<=v['ended']<=a['started']<=a['ended']
    assert a['metrics']['rms']==0 and a['metrics']['sample_duration_ms']==100
    assert a['ended']-a['started']<.1  # host read duration is not sample duration
    assert not r['same_experience_verified'] and not r['sensor_sync_verified'] and not r['persisted']
    assert not r['execution_authorized'] and r['missing_sources']==[]
    assert 'ep' not in [str(v) for v in r.values()] and 'pcm' not in repr(r)
    f.stream.read.assert_called_once_with(800)


def test_no_authorization_or_wrong_episode_scope_never_captures():
    f=Fixture();f.permission=False
    assert f.run()['status']=='AUTHORIZATION_REQUIRED'
    f.reader.get_episodic_node.assert_not_called()
    f.permission=True;f.reader.get_episodic_node.return_value['session_id']='other'
    assert f.run()['status']=='UNAVAILABLE'
    f.capture.assert_not_called();f.backend.PyAudio.assert_not_called()


def test_revocation_during_visual_capture_does_not_open_audio():
    f=Fixture()
    def revoke(roi):
        f.permission=False;return f.image(roi)
    f.capture.side_effect=revoke
    r=f.run();assert r['status']=='AUTHORIZATION_REQUIRED' and not r['events']
    f.backend.PyAudio.assert_not_called()


def test_revocation_during_audio_discards_both_events():
    f=Fixture()
    def revoke(frames):
        f.permission=False;return f.pcm(frames)
    f.stream.read.side_effect=revoke
    r=f.run();assert r['status']=='AUTHORIZATION_REQUIRED' and not r['events'] and not r['episode_linked']
    f.stream_manager.__exit__.assert_called_once()


def test_missing_audio_is_partial_not_silence():
    f=Fixture();f.stream.read.side_effect=lambda frames:b'\x00'
    r=f.run();assert r['status']=='PARTIAL' and r['missing_sources']==['audio_output']
    assert len(r['events'])==1 and r['host_gap_ms'] is None


def test_changed_episode_discards_observation():
    f=Fixture();f.reader.get_episodic_node.side_effect=[
        {'node_id':'ep','session_id':'chat','context':'ordinary'},
        {'node_id':'ep','session_id':'other','context':'ordinary'}]
    r=f.run();assert r['status']=='EPISODE_CHANGED' and not r['events']
    f.backend.PyAudio.assert_not_called()


def test_window_change_during_audio_discards_pair():
    f=Fixture()
    def moved(frames):
        f.app['hwnd']=99
        return f.pcm(frames)
    f.stream.read.side_effect=moved
    r=f.run()
    assert r['status']=='CONTEXT_CHANGED' and r['events']==[] and not r['episode_linked']
    f.stream_manager.__exit__.assert_called_once()


def test_geometry_change_while_polling_prevents_read():
    f=Fixture()
    def moved():
        f.app['window_rect']=(1,0,65,64)
        return 800
    f.stream.get_read_available.side_effect=moved
    r=f.run()
    assert r['status']=='CONTEXT_CHANGED' and r['events']==[]
    f.stream.read.assert_not_called()


def test_process_reuse_during_audio_discards_pair():
    f=Fixture()
    def reused(frames):
        f.birth=2.
        return f.pcm(frames)
    f.stream.read.side_effect=reused
    r=f.run()
    assert r['status']=='CONTEXT_CHANGED' and r['events']==[]


def test_window_change_after_episode_check_prevents_audio_open():
    f=Fixture()
    node={'node_id':'ep','session_id':'chat','context':'ordinary'}
    def changed():
        f.app['pid']=99
        return node
    calls=[]
    def lookup(eid):
        calls.append(eid)
        return changed() if len(calls)==2 else node
    f.reader.get_episodic_node.side_effect=lookup
    r=f.run()
    assert r['status']=='CONTEXT_CHANGED' and r['events']==[]
    f.capture.assert_called_once()
    f.backend.PyAudio.assert_not_called()
