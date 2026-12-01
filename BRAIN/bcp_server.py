# =============================================================================
# council/bcp_server.py — Gateway de Roteamento BCP
# =============================================================================

import asyncio
import logging
import websockets
from typing import Callable, Awaitable

from bcp_protocol import BCPEnvelope

logger = logging.getLogger("Council.BCPServer")

class BCPServer:
    """
    O "Hub" da Brainnet.
    Recebe Envelopes de qualquer nó (Navegador, VSCode, Robô) e entrega para a Brainnet.
    """
    def __init__(self, on_envelope_received: Callable[[BCPEnvelope], Awaitable[None]]):
        self.on_envelope_received = on_envelope_received
        self.connections: dict[str, websockets.WebSocketServerProtocol] = {}

    async def _handle_client(self, websocket):
        # Correção para versões novas do 'websockets'
        try:
            # Tenta pegar o path da forma nova
            path = websocket.request.path
        except AttributeError:
            # Tenta pegar da forma antiga
            path = websocket.path

        node_id = path.strip("/") if path else "unknown_node"

        self.connections[node_id] = websocket
        logger.info(f"🔌 Nó '{node_id}' conectado. Total: {len(self.connections)}")

        try:
            async for message in websocket:
                try:
                    envelope = BCPEnvelope.from_json(message)
                    envelope.origin_node = node_id

                    logger.info(f"📩 [{envelope.type}] recebido de {node_id}")

                    # Entrega para o Kernel processar em background
                    asyncio.create_task(self.on_envelope_received(envelope))

                except Exception as e:
                    logger.error(f"Erro ao processar Envelope: {e}")

        except websockets.ConnectionClosed:
            logger.info(f"🔌 Nó '{node_id}' desconectado.")
        finally:
            self.connections.pop(node_id, None)

    async def send_to_node(self, node_id: str, envelope: BCPEnvelope):
        """Envia uma mensagem para um nó específico (ou broadcast se node_id='all')."""
        if node_id == "all":
            targets = list(self.connections.values())
        else:
            if node_id not in self.connections:
                logger.warning(f"⚠️ Nó de destino '{node_id}' não encontrado.")
                return
            targets = [self.connections[node_id]]

        payload = envelope.to_json()
        for ws in targets:
            await ws.send(payload)

    async def start(self, host="localhost", port=8765):
        logger.info(f"🧠 BCP Server (Cognitivo) rodando em ws://{host}:{port}")
        async with websockets.serve(self._handle_client, host, port):
            await asyncio.Future()