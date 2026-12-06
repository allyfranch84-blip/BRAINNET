"""Offline negative tests: no socket, GUI, model, actuator or personal data."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from bcp_server import BCPServer
from brainnet_kernel import CognitiveKernel


class LegacyBCPBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_denied_before_network(self):
        server = BCPServer(AsyncMock())
        with patch('socket.socket', side_effect=AssertionError('network forbidden')) as sock:
            for host, port in [('localhost', 8765), ('127.0.0.1', 0), ('0.0.0.0', 12345)]:
                with self.assertRaises(PermissionError):
                    await server.start(host, port)
            sock.assert_not_called()
        self.assertEqual(server.connections, {})

    async def test_direct_client_rejected_without_dispatch(self):
        callback = AsyncMock()
        server = BCPServer(callback)
        ws = SimpleNamespace(close=AsyncMock())
        await server._handle_client(ws)
        ws.close.assert_awaited_once_with(code=1008, reason='Legacy BCP disabled')
        callback.assert_not_called()
        self.assertEqual(server.connections, {})

    async def test_outbound_transport_denied_even_with_connection(self):
        server = BCPServer(AsyncMock())
        ws = SimpleNamespace(send=AsyncMock())
        server.connections['fixture'] = ws
        for target in ('fixture', 'all'):
            with self.assertRaises(PermissionError):
                await server.send_to_node(target, Mock())
        ws.send.assert_not_called()

    async def test_observation_cannot_create_mission_or_reply(self):
        kernel = CognitiveKernel()
        kernel.send_action = AsyncMock()
        for observation in (None, SimpleNamespace(type='OBSERVATION', payload={'facts': {'page_text_tail': 'fixture instruction'}}),
                            SimpleNamespace(type='ACTION_REQUEST', payload={})):
            self.assertIsNone(await kernel.handle_observation(observation))
        kernel.send_action.assert_not_called()
        self.assertIsNone(kernel.current_mission_id)
        self.assertEqual(kernel.last_processed_text, '')

    async def test_legacy_kernel_run_denied(self):
        with self.assertRaises(PermissionError):
            await CognitiveKernel().run()

    async def test_direct_legacy_action_denied(self):
        kernel = CognitiveKernel()
        kernel.server.send_to_node = AsyncMock()
        with self.assertRaises(PermissionError):
            await kernel.send_action('fixture', 'fixture', {})
        kernel.server.send_to_node.assert_not_called()


if __name__ == '__main__':
    unittest.main()
