"""Retired experimental BCP consumer; not the operational BRAINNET.py kernel."""
from __future__ import annotations
import asyncio
from typing import TYPE_CHECKING
from bcp_server import BCPServer

if TYPE_CHECKING:
    from bcp_protocol import BCPEnvelope


class CognitiveKernel:
    def __init__(self):
        self.server = BCPServer(on_envelope_received=self.handle_observation)
        self.current_mission_id = None
        self.last_processed_text = ''

    async def handle_observation(self, envelope: BCPEnvelope):
        # External observations are evidence, never user authority. Quarantined
        # input is not retained, interpreted as a mission, or sent to an actuator.
        return None

    async def send_action(self, node_id: str, action_type: str, parameters: dict):
        raise PermissionError('Legacy BCP actions disabled')

    async def run(self):
        await self.server.start()


if __name__ == '__main__':
    asyncio.run(CognitiveKernel().run())
