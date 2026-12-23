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
        # These lifecycle fixtures use a fake window, not a real Win32 HWND.
        self.enterContext(patch('main_hotbar.os',SimpleNamespace(name='posix')))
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

    def test_child_is_opaque_topmost_and_restores_main(self):
        api=self.opened(ready=False)
        kw=self.create.call_args.kwargs
        self.assertEqual((kw['x'],kw['y'],kw['width'],kw['height']),hotbar_geometry((0,0,1920,1040)))
        self.assertFalse(kw['transparent'])
        self.assertTrue(kw['frameless'] and kw['on_top'] and kw['focus'])
        self.assertEqual(kw['background_color'],'#0d1119')
        self.assertFalse(kw['easy_drag'])
        self.main.hide.assert_not_called()
        self.assertTrue(api.ready()['ok'])
        self.main.hide.assert_called_once();self.child.show.assert_called_once()
        self.assertTrue(api.restore()['ok'])
        self.main.show.assert_called_once();self.child.destroy.assert_called_once()
        self.assertEqual(self.b._widget_mode,False)
        self.main.resize.assert_not_called()
        self.b._push_event.assert_called_once_with('aios:widget_closed',{})

    def test_windows_ready_places_native_window_before_hiding_main(self):
        api=self.opened(ready=False)
        native=Mock()
        native.main_monitor.return_value=((0,0,1920,1040),1.25)
        with patch('main_hotbar.os',SimpleNamespace(name='nt')), patch('main_hotbar.Win32Dock',return_value=native):
            def place(*args):
                self.main.hide.assert_not_called()
            native.place.side_effect=place
            self.assertTrue(api.ready()['ok'])
        native.place.assert_called_once_with((0,0,1920,1040),'right',None,False,1.25)
        self.main.hide.assert_called_once()

    def test_windows_ready_failure_preserves_main_window(self):
        api=self.opened(ready=False)
        with patch('main_hotbar.os',SimpleNamespace(name='nt')), patch('main_hotbar.Win32Dock',side_effect=RuntimeError('no HWND')):
            self.assertFalse(api.ready()['ok'])
        self.main.hide.assert_not_called()
        self.main.show.assert_called_once()
        self.child.destroy.assert_called_once()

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



class DockGeometryTests(unittest.TestCase):
    def test_four_edges_keep_all_pixels_inside_monitor_at_corner(self):
        from main_hotbar import EDGES
        for area in ((0,0,1920,1040),(-1600,-200,1600,860),(1920,0,1600,860)):
            for edge in EDGES:
                for expanded in (True,False):
                    for scale in (1,1.25,1.5):
                        for anchor in (-10000,10000):
                            x,y,w,h=hotbar_geometry(area,expanded,edge,anchor,scale)
                            ax,ay,aw,ah=area
                            self.assertGreaterEqual(x,ax);self.assertGreaterEqual(y,ay)
                            self.assertLessEqual(x+w,ax+aw);self.assertLessEqual(y+h,ay+ah)
                            if edge=='left':self.assertEqual(x,ax)
                            if edge=='right':self.assertEqual(x+w,ax+aw)
                            if edge=='top':self.assertEqual(y,ay)
                            if edge=='bottom':self.assertEqual(y+h,ay+ah)
                            if not expanded:self.assertEqual(w<h,edge in ('left','right'))

    def test_nearest_edge_has_corner_hysteresis_but_can_rotate(self):
        from main_hotbar import nearest_edge
        area=(0,0,1920,1040)
        self.assertEqual(nearest_edge(area,(1916,20),'right'),'right')
        self.assertEqual(nearest_edge(area,(1895,2),'right'),'right')
        self.assertEqual(nearest_edge(area,(1840,2),'right'),'top')
        self.assertEqual(nearest_edge(area,(960,1036)),'bottom')

    def test_native_minimum_width_is_measured_and_reanchored(self):
        from main_hotbar import Win32Dock
        from types import SimpleNamespace
        dock=Win32Dock.__new__(Win32Dock)
        dock._hwnd=lambda:1
        dock.con=SimpleNamespace(SWP_NOACTIVATE=16,SWP_NOOWNERZORDER=512,SWP_NOSIZE=1,HWND_TOPMOST=-1)
        # Simulate Windows enforcing 120 pixels instead of requested 52.
        state=[0,0,120,228]
        def pos(_hwnd,_z,x,y,w,h,flags):
            if flags&1:w,h=state[2]-state[0],state[3]-state[1]
            else:w=max(120,w)
            state[:]=[x,y,x+w,y+h]
        dock.gui=SimpleNamespace(SetWindowPos=Mock(side_effect=pos),GetWindowRect=lambda _hwnd:tuple(state))
        dock._shape=Mock();dock._style=Mock();dock._last_rect=None
        result=dock.place((0,0,1920,1040),'right',520,False,1)
        self.assertEqual(result,(1800,406,120,228))
        self.assertEqual(state[2],1920)
        self.assertEqual(dock.gui.SetWindowPos.call_count,1)
        dock._shape.assert_called_once_with(1,120,228,'right',False,1)
        # Repositioning again reuses actual size instead of crossing seam.
        dock.place((0,0,1920,1040),'right',600,False,1)
        self.assertEqual(dock.gui.SetWindowPos.call_count,2)
        self.assertEqual(state[2],1920)
        # Simulate an unexpected enlargement on a later rotation/resize.
        state[:]=[0,0,50,50];dock._mode_key=None;dock._last_rect=None
        dock.place((0,0,1920,1040),'right',600,False,1)
        self.assertEqual(dock.gui.SetWindowPos.call_count,4)
        self.assertEqual(state[2],1920)

    def test_native_mask_covers_entire_rectangle_in_all_orientations(self):
        from main_hotbar import _region_parts,EDGES
        for edge in EDGES:
            for chat in (False,True):
                for scale in (1,1.5):
                    w,h=(120,228) if edge in ('left','right') else (228,120)
                    if chat:w,h=440,520
                    self.assertEqual(_region_parts(w,h,edge,chat,scale),
                                     [('round',(0,0,w,h),round(6*scale))])

    def test_explicit_drag_crosses_monitor_and_releases_on_new_edge(self):
        from main_hotbar import HotbarSession
        session=HotbarSession(Mock(),'http://127.0.0.1:5198',Mock(),(0,0,1920,1040),Mock())
        session.trusted=lambda:True
        session._ready=True;session.window=Mock()
        native=SimpleNamespace(contains_cursor=lambda:True,point=Mock(),monitor=Mock(),place=Mock())
        session._native=native
        self.assertFalse(session.dock('move')['ok'])
        self.assertTrue(session.dock('start')['ok'])
        native.point.return_value=(1935,420)
        native.monitor.return_value=((1920,0,1600,860),1.25)
        self.assertEqual(session.dock('move')['edge'],'left')
        native.point.return_value=(2600,2)
        self.assertEqual(session.dock('end')['edge'],'top')
        self.assertEqual(session.area,(1920,0,1600,860))
        self.assertFalse(session.dock('move')['ok'])
        session.resize_chat(True)
        native.place.assert_called_with((1920,0,1600,860),'top',2600,True,1.25)


    def test_region_handled_by_windows_not_deleted_after_success(self):
        from main_hotbar import Win32Dock
        dock=Win32Dock.__new__(Win32Dock)
        dock.gdi=Mock();dock.user=Mock();dock._shape_key=None
        dock.gdi.CreateRectRgn.return_value=100
        dock.gdi.CreateRoundRectRgn.return_value=104
        dock.gdi.CombineRgn.return_value=2;dock.user.SetWindowRgn.return_value=1
        dock._shape(9,120,228,'right',False,1)
        dock.user.SetWindowRgn.assert_called_once_with(9,100,True)
        deleted=[c.args[0] for c in dock.gdi.DeleteObject.call_args_list]
        self.assertEqual(set(deleted),{104})
        self.assertNotIn(100,deleted)

if __name__=='__main__':unittest.main()
