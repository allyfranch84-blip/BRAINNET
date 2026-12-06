"""Quarantined legacy BCP transport. No network listener or remote dispatch.

The wire protocol remains available in bcp_protocol for offline use. A future
transport must undergo an independent authorization and isolation review.
"""
from __future__ import annotations
from typing import TYPE_CHECKING, Awaitable, Callable

if TYPE_CHECKING:
    from bcp_protocol import BCPEnvelope


class BCPServer:
    def __init__(self, on_envelope_received: Callable[[BCPEnvelope], Awaitable[None]]):
        self.on_envelope_received = on_envelope_received
        self.connections = {}

    async def _handle_client(self, websocket):
        # Defensive even if an external caller supplies its own listener.
        await websocket.close(code=1008, reason='Legacy BCP disabled')

    async def send_to_node(self, node_id: str, envelope: BCPEnvelope):
        raise PermissionError('Legacy BCP transport disabled')

    async def start(self, host='localhost', port=8765):
        # No opt-in bypass: migration requires a reviewed authenticated transport.
        raise PermissionError('Legacy BCP transport disabled')
