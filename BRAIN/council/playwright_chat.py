# =============================================================================
# council/playwright_chat.py — Agente Cognitivo Baseado em Affordances
# =============================================================================

import asyncio
import logging
import time
from typing import Optional
from .ports import ChatPort, ChatTurn
from .playwright_browser import PlaywrightBrowserAdapter
from .playwright_perception import PlaywrightPerception
from .cursor_manager import CursorManager

logger = logging.getLogger("Council.CognitiveChat")

class WebConversationProvider(ChatPort):
    def __init__(self, name: str, url: str, browser: PlaywrightBrowserAdapter):
        self.name = name
        self.url = url
        self.browser = browser
        self.is_open = False
        self.last_response = ""
        
        # Cria um cursor exclusivo para este chat
        self.cursor_manager = CursorManager()
        self.my_cursor = self.cursor_manager.create_cursor(f"cursor_{self.name}", "browser_window")

    async def _ensure_open(self):
        if not self.is_open:
            await self.browser.open(self.url)
            self.is_open = True

    async def send_prompt(self, prompt: str) -> None:
        await self._ensure_open()
        perception = PlaywrightPerception(self.browser.page)
        
        # 1. PERCEBER (O que tem na tela?)
        scene = await perception.perceive()
        
        # 2. IDENTIFICAR (Onde está a caixa de texto?)
        textbox = scene.find_object("textbox", role="prompt")
        if not textbox:
            textbox = scene.find_object("textbox") # Fallback para qualquer textbox

        if not textbox:
            raise RuntimeError(f"Não encontrei a caixa de texto no {self.name}.")

        # 3. FOCAR CURSOR VIRTUAL
        self.cursor_manager.focus_object(self.my_cursor.cursor_id, textbox)
        logger.info(f"[{self.name}] Cursor focado no objeto '{textbox.id}'")

        # 4. AGIR (Digitar)
        textarea = self.browser.page.locator('textarea, [role="textbox"]').first
        await textarea.fill(prompt)
        
        # 5. ENVIAR
        logger.info(f"[{self.name}] Enviando mensagem...")
        send_btn = scene.find_object("button", role="send")
        
        if send_btn:
            btn = self.browser.page.locator('button').nth(int(send_btn.id.split('_')[1]))
            await btn.click()
        elif textbox.bbox:
            # Fallback Geométrico
            btn_x = textbox.bbox["x"] + textbox.bbox["width"] - 20
            btn_y = textbox.bbox["y"] + (textbox.bbox["height"] / 2)
            await self.browser.click_at(btn_x, btn_y)
        else:
            await self.browser.page.keyboard.press("Enter")

    async def wait_generation(self, timeout: float = 180.0) -> bool:
        """Aguarda usando Estabilidade de Texto no Modelo Mental."""
        perception = PlaywrightPerception(self.browser.page)
        start_time = time.time()
        last_text = ""
        stable_count = 0
        
        logger.info("Aguardando resposta (Estabilidade de Texto)...")
        
        while (time.time() - start_time) < timeout:
            scene = await perception.perceive()
            
            # Pega a última mensagem do modelo mental
            latest_msg = scene.get_latest_message()
            current_text = latest_msg.text if latest_msg else ""
            
            if current_text and current_text == last_text:
                stable_count += 1
                if stable_count >= 4: # 2 segundos estável
                    logger.info("Resposta estabilizada.")
                    self.last_response = current_text
                    return True
            else:
                stable_count = 0
                last_text = current_text
            
            await asyncio.sleep(0.5)
            
        logger.warning("Timeout aguardando resposta.")
        self.last_response = last_text
        return False

    async def read_response(self) -> ChatTurn:
        return ChatTurn(role="assistant", content=self.last_response, model=self.name)

    def extract_code(self, turn: ChatTurn) -> list[dict[str, str]]:
        import re
        blocks = re.findall(r"```(?:python)?\n(.*?)```", turn.content, re.DOTALL)
        return [{"language": "python", "code": b.strip()} for b in blocks]

    def extract_markdown(self, turn: ChatTurn) -> str:
        return turn.content

    def detect_error(self, turn: ChatTurn) -> Optional[str]:
        if "usage limit" in turn.content.lower() or "too many requests" in turn.content.lower():
            return "Rate limit atingido no " + self.name
        return None

    async def new_chat(self) -> None:
        await self.browser.open(self.url)
        self.last_response = ""

    async def continue_chat(self, chat_id: str) -> None:
        pass