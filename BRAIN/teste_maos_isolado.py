# =============================================================================
# teste_maos_isolado.py
# =============================================================================

import asyncio
import logging
from council.playwright_browser import PlaywrightBrowserAdapter
from council.playwright_perception import PlaywrightPerception
from council.cursor_manager import CursorManager

logging.basicConfig(level=logging.INFO, format="%(message)s")

async def main():
    print("🚀 INICIANDO TESTE E2E ISOLADO (MÃOS)")
    
    THORIUM_PATH = r"A:\Thorium\Application\thorium.exe"
    
    browser = PlaywrightBrowserAdapter(
        headless=False, 
        profile_name="chatgpt",
        executable_path=THORIUM_PATH
    )
    
    try:
        print("Abrindo ChatGPT...")
        await browser.open("https://chatgpt.com")
        await asyncio.sleep(5) 
        
        perception = PlaywrightPerception(browser.page)
        
        print("\n👁️  PERCEBENDO A TELA...")
        scene = await perception.perceive()
        
        textbox = scene.find_object("textbox", role="prompt") or scene.find_object("textbox")
        if not textbox:
            print("❌ FALHA: Não encontrei a caixa de texto.")
            return

        print(f"✅ Caixa de texto encontrada: {textbox.id}")
        
        print("\n✍️  DIGITANDO COMO HUMANO...")
        textarea = browser.page.locator('#prompt-textarea, textarea, [contenteditable="true"], [data-mobile-composer-prompt]').first
        await textarea.click()
        await asyncio.sleep(0.5)
        await textarea.type("Qual é a capital do Brasil? Responda em uma frase curta.", delay=50)
        await asyncio.sleep(1)
        
        print("\n🖱️  CLICANDO NO BOTÃO DE ENVIAR...")
        send_btn = scene.find_object("button", role="send")
        
        if send_btn and send_btn.bbox:
            btn_x = send_btn.bbox["x"] + (send_btn.bbox["width"] / 2)
            btn_y = send_btn.bbox["y"] + (send_btn.bbox["height"] / 2)
            print(f"✅ Botão encontrado via DOM! Clicando em X:{btn_x}, Y:{btn_y}")
            await browser.click_at(btn_x, btn_y)
        else:
            print("⚠️ Botão não encontrado no DOM. Usando Mouse Virtual pela geometria...")
            if textbox.bbox:
                btn_x = textbox.bbox["x"] + textbox.bbox["width"] - 20
                btn_y = textbox.bbox["y"] + textbox.bbox["height"] - 20
                await browser.click_at(btn_x, btn_y)
            else:
                print("⚠️ Sem geometria. Usando ENTER...")
                await textarea.press("Enter")
            
        # --- ESPERAR E LER ---
        print("\n👀 AGUARDANDO ESTABILIDADE DE TEXTO...")
        last_text = ""
        stable_count = 0
        
        for i in range(60):
            scene = await perception.perceive()
            latest_msg = scene.get_latest_message()
            current_text = latest_msg.text if latest_msg else ""
            
            if current_text and current_text == last_text:
                stable_count += 1
                if stable_count >= 4:
                    break
            else:
                stable_count = 0
                last_text = current_text
            await asyncio.sleep(0.5)
            
        print("\n" + "="*50)
        print("🗣️  RESPOSTA EXTRAÍDA DO WORLD MODEL:")
        print(last_text if last_text else "Nenhum texto capturado.")
        print("="*50 + "\n")
        
        if not last_text:
            print("⚠️  Nenhum texto capturado. Gerando debug...")
            await browser.capture("./debug_screenshot.png")
            print("📸 Print salvo em: ./debug_screenshot.png")
            
            # SALVANDO O HTML NOVAMENTE
            html = await browser.page.content()
            with open("./debug_page.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("📄 HTML salvo em: ./debug_page.html")
            
    except Exception as e:
        print(f"\n❌ ERRO: {e}")
    finally:
        print("Fechando navegador...")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())