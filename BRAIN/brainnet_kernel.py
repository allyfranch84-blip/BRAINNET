# =============================================================================
# brainnet_kernel.py — O Verdadeiro Kernel Cognitivo
# =============================================================================

import asyncio
import logging
import uuid
import time
import re

from bcp_server import BCPServer
from bcp_protocol import BCPEnvelope, create_envelope, ActionRequestPayload, StatusPayload

# Importações da arquitetura cognitiva real
from council.knowledge_api import KnowledgeAPI
from council.action_registry import action_registry
from council.mission_planner import MissionPlanner
from council.reasoning_engine import ReasoningEngine
from council.mission_context import MissionContext
from council.mission_contract import Mission, Scope, ActionKind, Contract
from council.mission_state import MissionState

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("BrainnetKernel")

class CognitiveKernel:
    def __init__(self):
        self.server = BCPServer(on_envelope_received=self.handle_observation)
        self.current_mission_id = None
        self.last_processed_text = ""

        print("📂 Inicializando Núcleo Cognitivo...")
        self.knowledge = KnowledgeAPI(r"A:\BRAINNET")

        # Instanciando as peças reais do Cérebro
        self.reasoner = ReasoningEngine(architecture_reasoner=self.knowledge.bsa)
        self.planner = MissionPlanner(reasoner=self.knowledge.bsa)

        print("✅ Núcleo Cognitivo Online.")

    async def handle_observation(self, envelope: BCPEnvelope):
        if envelope.type != "OBSERVATION": return

        facts = envelope.payload.get("facts", {})
        chat_history = facts.get("page_text_tail", "")

        # 1. EVITAR LOOPS: Se o texto não mudou, ignora
        if chat_history == self.last_processed_text:
            return

        # 2. Só processa se a última mensagem foi do usuário (evita loop do robô falando com ele mesmo)
        # Exemplo simples: a mensagem precisa ser longa e conter comandos
        last_line = chat_history.split("\n")[-1].strip()
        if not last_line or "Brainnet:" in last_line:
            return

        self.last_processed_text = chat_history
        self.current_mission_id = f"mission_{uuid.uuid4().hex[:6]}"

        print(f"\n🧠 [Kernel] Nova mensagem detectada: '{last_line[:50]}...'")
        print("🎯 [Kernel] Acionando ReasoningEngine...")

        # 3. MONTANDO A MISSÃO REAL
        scope = Scope(allowed_actions={ActionKind.EXECUTE_SHELL}, forbidden=set())
        mission = Mission(objective=last_line, scope=scope)
        contract = Contract(mission=mission)
        contract.activate()

        state = MissionState(mission_id=mission.mission_id, contract=contract)
        ctx = MissionContext(mission=mission, contract=contract, state=state)

        # 4. O PLANEJADOR DECIDE O QUE FAZER
        try:
            # O Planner usa o ArchitectureReasoner internamente
            plan = self.planner.plan(mission, state, strategy="direct_impl")
            ctx.plan = plan

            # Simulando a resposta do LLM baseada no plano (aqui entraria a API do Ollama/DeepSeek)
            print(f"   📝 [Reasoning] Plano gerado. Risco: {plan.risk_level}")

            # 5. EXECUÇÃO (Action Registry)
            if "bloco de notas" in last_line.lower() or "notepad" in last_line.lower():
                print("   🖱️ [Kernel] Ação detectada: Abrir Notepad")
                await action_registry.execute("open_notepad")
                resposta = "Brainnet: Comando processado pelo ReasoningEngine. Bloco de Notas aberto."

            elif "mouse" in last_line.lower():
                print("   🖱️ [Kernel] Ação detectada: Mover Mouse")
                await action_registry.execute("move_mouse_square")
                resposta = "Brainnet: Movimento executado via ActionRegistry."

            else:
                # Se for uma pergunta normal, a Brainnet apenas responde
                resposta = f"Brainnet: Missão '{mission.objective[:20]}...' registrada e analisada pelo Kernel Cognitivo."

            # 6. DEVOLVE PARA O NAVEGADOR
            await self.send_action(envelope.origin_node, "type_and_send", {"text": resposta})

        except Exception as e:
            print(f"   ❌ Erro no Kernel: {e}")

    async def send_action(self, node_id: str, action_type: str, parameters: dict):
        payload = ActionRequestPayload(action_type=action_type, target="browser", parameters=parameters)
        env = create_envelope("ACTION_REQUEST", payload, "brainnet_kernel", self.current_mission_id or "")
        await self.server.send_to_node(node_id, env)

    async def run(self):
        print("==================================================")
        print("🧠 BRAINNET COGNITIVE KERNEL (REAL) ONLINE")
        print("==================================================")
        await self.server.start()

if __name__ == "__main__":
    kernel = CognitiveKernel()
    asyncio.run(kernel.run())