import threading
import unittest
from unittest.mock import Mock
from control_gateway import RuntimeDispatcher,validate_runtime_request

class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.lifecycle=Mock()
        self.lifecycle.lock=threading.RLock()
        self.lifecycle.reload_requested=threading.Event()
        self.call=Mock(return_value={'ok':True})
        self.gateway=RuntimeDispatcher(self.lifecycle,self.call,lambda:1000)
        self.request={'id':'a'*32,'tool':'move_owned_cursor','monitor':1,'expires':1030}
    def test_replay_denied(self):
        self.assertEqual(self.gateway.handle(self.request)['status'],'DISPATCHED')
        self.assertEqual(self.gateway.handle(self.request)['status'],'DUPLICATE_REQUEST')
        self.call.assert_called_once()
    def test_restricted_runtime(self):
        for tool in ('restart','apply_reviewed','submit_goal','shell','capture'):
            self.assertFalse(validate_runtime_request({**self.request,'tool':tool},1000))
        self.assertFalse(validate_runtime_request({**self.request,'monitor':True},1000))
        self.assertFalse(validate_runtime_request({**self.request,'expires':999},1000))
        self.assertFalse(validate_runtime_request({**self.request,'expires':1100},1000))
    def test_reload_prevents_dispatch(self):
        self.lifecycle.reload_requested.set()
        self.assertEqual(self.gateway.handle(self.request)['status'],'CONTROLLER_RELOADING')
        self.call.assert_not_called()
    def test_read_is_repeatable(self):
        request={'id':'b'*32,'tool':'get_task','expires':1030}
        self.assertEqual(self.gateway.handle(request)['status'],'DISPATCHED')
        self.assertEqual(self.gateway.handle(request)['status'],'DISPATCHED')
        self.assertEqual(self.call.call_count,2)
