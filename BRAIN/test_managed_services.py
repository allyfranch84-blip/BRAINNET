"""Contract tests only; no real process launch or network."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from managed_services import ManagedServices, service_env, port_bind_state


class ManagedServicesTests(unittest.TestCase):
    def test_external_vite_is_not_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = ManagedServices(Path(tmp), Path(tmp))
            with patch('managed_services.probe', return_value=True), patch('managed_services.subprocess.Popen') as spawn:
                self.assertEqual(s._ensure_one('vite'), 'EXTERNAL_VITE_ACTIVE')
                self.assertEqual(s._ensure_one('ollama'), 'READY')
                spawn.assert_not_called()

    def test_occupied_port_never_spawns(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = ManagedServices(Path(tmp), Path(tmp))
            with patch('managed_services.probe', return_value=False), patch('managed_services.port_bind_state', return_value={"status":"BIND_BLOCKED","errno":10048,"winerror":10048}), patch('managed_services.subprocess.Popen') as spawn:
                self.assertEqual(s._ensure_one('vite'), 'PORT_BIND_BLOCKED')
                self.assertEqual(s.bind_checks['vite']['winerror'], 10048)
                spawn.assert_not_called()

    def test_bind_uses_loopback_without_tcp_connection(self):
        with patch('managed_services.socket.socket') as factory, patch('managed_services.socket.create_connection', side_effect=AssertionError('must not connect')):
            candidate = factory.return_value.__enter__.return_value
            self.assertEqual(port_bind_state(5198), {"status":"AVAILABLE"})
            candidate.bind.assert_called_once_with(("127.0.0.1", 5198))
            candidate.bind.side_effect = OSError(10048, "in use")
            self.assertEqual(port_bind_state(5198)["status"], "BIND_BLOCKED")
            self.assertEqual(port_bind_state(5198)["errno"], 10048)

    def test_available_port_reaches_launch_preconditions(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = ManagedServices(Path(tmp), Path(tmp))
            with patch('managed_services.probe', return_value=False), patch('managed_services.port_bind_state', return_value={"status":"AVAILABLE"}), patch.object(s, '_command', return_value=None) as cmd:
                self.assertEqual(s._ensure_one('vite'), 'EXECUTABLE_OR_DEPENDENCIES_MISSING')
                cmd.assert_called_once_with('vite')

    def test_child_environment_excludes_supervision_secrets(self):
        with patch.dict(os.environ, {'BRAINNET_CONTROL_TOKEN':'example',
             'BRAINNET_SUPERVISOR_TOKEN':'example','PATH':'local'}, clear=True):
            self.assertEqual(service_env(), {'PATH':'local','OLLAMA_HOST':'127.0.0.1:11435'})

    def test_shutdown_only_owned_handles(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = ManagedServices(Path(tmp), Path(tmp))
            owned = Mock()
            owned.poll.return_value = None
            s.processes['vite'] = owned
            s.close()
            owned.terminate.assert_called_once()
            owned.wait.assert_called_once_with(timeout=8)


if __name__ == '__main__':
    unittest.main()
