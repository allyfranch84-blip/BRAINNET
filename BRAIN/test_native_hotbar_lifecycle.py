"""Native window contract tests. No Qt, OS windows or actual desktop input."""
import ast
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, Any
from unittest.mock import Mock, patch
import threading
import unittest
from main_hotbar import HotbarAPI, HotbarSession, choose_work_area, hotbar_geometry, local_hotbar_url

ROOT=Path(__file__).resolve().parent

class Event:
    def __init__(self):self.callbacks=[]
    def __iadd__(self,callback):self.callbacks.append(callback);return self
    def fire(self):
        for callback in self.callbacks:callback()

def bridge_class(webview):
    cls=next(n for n in ast.parse((ROOT/'BRAINNET.py').read_text(encoding='utf-8')).body
             if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    names={'set_widget_mode','_hotbar_closed','_close_hotbar_for_shutdown',
           'close_window','hotbar_claim','hotbar_complete'}
    methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in names]
    ns={'Dict':Dict,'Any':Any,'logger':Mock(),'webview':webview}
    exec(compile(ast.Module(body=methods,type_ignores=[]),'bridge','exec'),ns)
    return type('Bridge',(),{n.name:ns[n.name] for n in methods})

class HotbarNativeContract(unittest.TestCase):
    def setUp(self):
        self.main=Mock(x=100,y=10,width=900,height=700)
        self.child=Mock()
        self.child.events.closed=Event()
        self.child.get_current_url.return_value='http://127.0.0.1:5198/?hotbar=1'
        self.screens=[SimpleNamespace(x=0,y=0,width=1920,height=1080,frame=SimpleNamespace(X=0,Y=0,Width=1920,Height=1040)),
            SimpleNamespace(x=-1600,y=0,width=1600,height=900,frame=None)]
        self.create=Mock(return_value=self.child)
        self.timer=Mock()
        self.enterContext(patch('main_hotbar.Timer',return_value=self.timer))
        self.b=bridge_class(SimpleNamespace(screens=self.screens,create_window=self.create))()
        self.b._window=self.main
        self.b._hotbar_session=None
        self.b._hotbar_lock=threading.RLock()
        self.b._widget_mode=False
        self.b._preview_origin='http://127.0.0.1:5198'
        self.b._push_event=Mock()
        self.b.get_voice_status=Mock(return_value={'ok':True,'active':False})
        self.b.set_voice=Mock(return_value={'ok':True,'active':True})

    def opened(self,ready=True):
        self.assertEqual(self.b.set_widget_mode(True),{'ok':True,'widget':True})
        api=self.create.call_args.kwargs['js_api']
        self.assertIsInstance(api,HotbarAPI)
        if ready:self.assertTrue(api.ready()['ok'])
        return api

    def test_child_is_transparent_topmost_and_restores_main(self):
        api=self.opened(ready=False)
        kw=self.create.call_args.kwargs
        self.assertEqual((kw['x'],kw['y'],kw['width'],kw['height']),hotbar_geometry((0,0,1920,1040)))
        self.assertTrue(kw['transparent'] and kw['frameless'] and kw['on_top'] and kw['focus'])
        self.assertFalse(kw['easy_drag'])
        self.main.hide.assert_not_called()
        self.assertTrue(api.ready()['ok'])
        self.main.hide.assert_called_once();self.child.show.assert_called_once()
        self.assertTrue(api.restore()['ok'])
        self.main.show.assert_called_once();self.child.destroy.assert_called_once()
        self.assertEqual(self.b._widget_mode,False)
        self.main.resize.assert_not_called()
        self.b._push_event.assert_called_once_with('aios:widget_closed',{})

    def test_pending_message_is_claimed_once_and_returns_exact_reply(self):
        api=self.opened()
        r=api.send('  olá  ')
        self.assertTrue(r['ok'])
        self.assertIn(r['id'],self.main.evaluate_js.call_args.args[0])
        self.assertNotIn('olá',self.main.evaluate_js.call_args.args[0])
        self.assertFalse(api.send('duplicada')['ok'])
        self.assertTrue(api.status()['pending'])
        self.assertEqual(self.b.hotbar_claim(r['id']),{'ok':True,'text':'olá'})
        self.assertFalse(self.b.hotbar_claim(r['id'])['ok'])
        self.assertFalse(self.b.hotbar_complete('other','err','CONVERSATION')['ok'])
        self.assertTrue(self.b.hotbar_complete(r['id'],'resposta local','CONVERSATION')['ok'])
        state=api.status();self.assertFalse(state['pending']);self.assertEqual(state['result']['reply'],'resposta local')

    def test_unclaimed_message_times_out_without_redispatch(self):
        api=self.opened()
        with patch('main_hotbar.monotonic',return_value=0):r=api.send('teste')
        with patch('main_hotbar.monotonic',return_value=16):
            state=api.status()
        self.assertFalse(state['pending'])
        self.assertEqual(state['result']['status'],'UNAVAILABLE')
        self.assertFalse(self.b.hotbar_claim(r['id'])['ok'])
        self.main.evaluate_js.assert_called_once()

    def test_expand_and_collapse_reposition_on_same_edge(self):
        api=self.opened()
        for expanded in (True,False):
            self.assertTrue(api.set_chat(expanded)['ok'])
            x,y,w,h=hotbar_geometry((0,0,1920,1040),expanded)
            self.child.resize.assert_called_with(w,h)
            self.child.move.assert_called_with(x,y)
        self.main.resize.assert_not_called()

    def test_duplicate_activation_and_native_close(self):
        api=self.opened()
        self.assertTrue(self.b.set_widget_mode(True)['ok'])
        self.create.assert_called_once()
        self.child.events.closed.fire()
        self.main.show.assert_called_once()
        self.child.destroy.assert_not_called()
        self.assertFalse(self.b._widget_mode)
        self.assertFalse(api.send('old')['ok'])

    def test_start_failure_does_not_hide_main(self):
        self.create.side_effect=RuntimeError('not available')
        self.assertFalse(self.b.set_widget_mode(True)['ok'])
        self.main.hide.assert_not_called()
        self.assertIsNone(self.b._hotbar_session)

    def test_readiness_timeout_keeps_main_visible(self):
        self.opened(ready=False)
        self.b._hotbar_session._startup_timeout()
        self.main.hide.assert_not_called()
        self.main.show.assert_called_once()
        self.child.destroy.assert_called_once()

    def test_close_main_closes_only_child_without_restoration(self):
        self.opened()
        self.assertEqual(self.b.close_window(),{'ok':True})
        self.child.destroy.assert_called_once();self.main.destroy.assert_called_once()
        self.main.show.assert_not_called()

    def test_reject_foreign_origin_and_invalid_text(self):
        api=self.opened()
        self.assertFalse(api.send(' '*5)['ok'])
        self.assertFalse(api.send('x'*4001)['ok'])
        self.child.get_current_url.return_value='https://example.org/?hotbar=1'
        self.assertFalse(api.send('é externo')['ok'])
        self.main.evaluate_js.assert_not_called()
        self.assertFalse(api.microphone()['ok'])
        self.b.set_voice.assert_not_called()

    def test_user_mic_toggle_routes_existing_voice(self):
        api=self.opened()
        self.assertTrue(api.microphone()['active'])
        self.b.set_voice.assert_called_once_with(True)

    def test_screen_geometry_negative_coordinates_and_small_monitor(self):
        area=choose_work_area(self.screens,-800,400)
        self.assertEqual(area,(-1600,0,1600,900))
        self.assertEqual(hotbar_geometry(area,True),( -440,190,440,520))
        self.assertEqual(hotbar_geometry((0,0,320,400),True),(0,0,320,400))
        with self.assertRaises(ValueError):local_hotbar_url('https://example.org/')

if __name__=='__main__':unittest.main()
