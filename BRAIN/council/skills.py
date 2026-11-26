# =============================================================================
# council/skills.py — Habilidades que a Brainnet pode executar
# =============================================================================

from abc import ABC, abstractmethod
from typing import Any
from .world_model import Scene, SemanticObject
from .playwright_browser import PlaywrightBrowserAdapter
from .cursor_manager import CursorManager

class BaseSkill(ABC):
    """Qualquer habilidade (Browser, Desktop, Terminal, etc.) implementa isto."""
    @abstractmethod
    async def execute(self, scene: Scene, cursor: CursorManager, **kwargs) -> Any:
        pass

class TypeAndSendSkill(BaseSkill):
    """
    Habilidade: Encontrar uma caixa de texto, digitar algo e enviar.
    Funciona no ChatGPT, DeepSeek, Google, VSCode (se adaptado), etc.
    """
    def __init__(self, browser: PlaywrightBrowserAdapter):
        self.browser = browser

    async def execute(self, scene: Scene, cursor: CursorManager, text: str) -> bool:
        # 1. Encontra a caixa de texto no Modelo Mental (World Model)
        textbox = scene.find_object("textbox", role="prompt") or scene.find_object("textbox")
        
        if not textbox:
            print("❌ Skill: Caixa de texto não encontrada no World Model.")
            return False

        # 2. Foca o Cursor Virtual
        cursor.focus_object("cursor_browser", textbox)
        
        # 3. Ação (usa o adaptador de navegador para digitar)
        # Nota: O adaptador real pode ser substituído por UI Automation depois
        page = self.browser.page
        if not page: return False

        locator = page.locator('textarea, [contenteditable="true"], #prompt-textarea').first
        await locator.click()
        await locator.fill(text)
        
        # 4. Envia (Tenta o botão via DOM, se não achar, tenta o ENTER)
        send_btn = scene.find_object("button", role="send")
        if send_btn and send_btn.bbox:
            btn_x = send_btn.bbox["x"] + (send_btn.bbox["width"] / 2)
            btn_y = send_btn.bbox["y"] + (send_btn.bbox["height"] / 2)
            await self.browser.click_at(btn_x, btn_y)
        else:
            await page.keyboard.press("Enter")
            
        return True

class ReadLastMessageSkill(BaseSkill):
    """Habilidade: Ler a última mensagem da tela."""
    async def execute(self, scene: Scene, cursor: CursorManager, **kwargs) -> str:
        msg = scene.get_latest_message()
        return msg.text if msg else ""