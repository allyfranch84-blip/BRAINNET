# =============================================================================
# council/playwright_perception.py
# =============================================================================

import logging
from playwright.async_api import Page
from .world_model import Scene, Window, Panel, SemanticObject

logger = logging.getLogger("Council.Perception")

class PlaywrightPerception:
    def __init__(self, page: Page):
        self.page = page

    async def perceive(self) -> Scene:
        scene = Scene()
        if not self.page: return scene

        win_id = "browser_window"
        window = Window(id=win_id, title=await self.page.title())
        scene.windows[win_id] = window
        main_panel = Panel(name="main")
        window.panels["main"] = main_panel

        # 1. Caixa de Texto (Desktop e Mobile)
        textboxes = await self.page.locator('#prompt-textarea, textarea, [contenteditable="true"], [data-mobile-composer-prompt]').all()
        for i, tb in enumerate(textboxes):
            if not await tb.is_visible(): continue
            bbox = await tb.bounding_box()
            main_panel.objects.append(
                SemanticObject(id=f"textbox_{i}", obj_type="textbox", role="prompt", bbox=bbox)
            )

        # 2. Botões (Desktop, Mobile e Aria-labels)
        # O ChatGPT Desktop usa data-testid="send-button" ou "composer-submit"
        # O ChatGPT Mobile usa data-composer-submit
        btn_selectors = [
            'button[data-testid="send-button"]', 
            'button[data-testid="composer-submit"]',
            'button[data-composer-submit]',
            'button[aria-label*="Send"]',
            'button[aria-label*="Enviar"]'
        ]
        
        for sel in btn_selectors:
            btn = self.page.locator(sel).first
            if await btn.count() > 0 and await btn.is_visible():
                bbox = await btn.bounding_box()
                main_panel.objects.append(
                    SemanticObject(id=f"btn_send", obj_type="button", role="send", bbox=bbox)
                )
                break # Achou um, não precisa procurar os outros

        # 3. Mensagens
        msg_locator = self.page.locator('article[data-testid^="conversation-turn"], [data-message-author-role="assistant"]')
        messages = await msg_locator.all()
        
        for i, msg in enumerate(messages):
            try:
                if not await msg.is_visible(): continue
                text = await msg.inner_text()
                if text.strip():
                    main_panel.objects.append(
                        SemanticObject(id=f"msg_{i}", obj_type="message", text=text)
                    )
            except Exception:
                pass

        scene.active_window_id = win_id
        return scene