# =============================================================================
# teste_cognitivo.py — A Prova do Modelo Mental
# =============================================================================

import asyncio
import logging
from council.playwright_browser import PlaywrightBrowserAdapter
from council.playwright_perception import PlaywrightPerception
from council.cursor_manager import CursorManager
from council.skills import TypeAndSendSkill, ReadLastMessageSkill

logging.basicConfig(level=logging.INFO, format="%(message)s")

async def main():
    print("🧠 INICIANDO TESTE COGNITIVO (WORLD MODEL + SKILLS)")
    
    THORIUM_PATH = r"A:\Thorium\Application\thorium.exe"
    
    # 1. Abre o navegador (O "Mundo Externo")
    browser = PlaywrightBrowserAdapter(
        headless=False, 
        profile_name="chatgpt",
        executable_path=THORIUM_PATH
    )
    
    try:
        await browser.open("https://chatgpt.com")
        await asyncio.sleep(5)
        
        # 2. Percepção (Os "Olhos")
        perception = PlaywrightPerception(browser.page)
        scene = await perception.perceive()
        
        # 3. Cursor (A "Atenção")
        cursor_mgr = CursorManager()
        cursor_mgr.create_cursor("cursor_browser", "browser_window")
        
        # 4. Habilidades (As "Mãos")
        type_skill = TypeAndSendSkill(browser)
        read_skill = ReadLastMessageSkill()
        
        # --- EXECUÇÃO COGNITIVA ---
        print("\n👁️  Percebendo a tela e executando Skill...")
        
        success = await type_skill.execute(
            scene=scene, 
            cursor=cursor_mgr, 
            text="Qual é a capital do Brasil?"
        )
        
        if not success:
            print("❌ Falha ao executar a habilidade.")
            return
            
        print("✅ Habilidade executada. Aguardando resposta...")
        
        # Loop de Percepção Ativa
        last_text = ""
        stable_count = 0
        for i in range(60):
            scene = await perception.perceive() # Percebe o novo estado
            current_text = await read_skill.execute(scene, cursor_mgr)
            
            if current_text and current_text == last_text:
                stable_count += 1
                if stable_count >= 4:
                    break
            else:
                stable_count = 0
                last_text = current_text
            await asyncio.sleep(0.5)
            
        print("\n" + "="*50)
        print("🗣️  RESPOSTA (via World Model):")
        print(last_text if last_text else "Nenhum texto capturado.")
        print("="*50 + "\n")
        
    except Exception as e:
        print(f"\n❌ ERRO: {e}")
    finally:
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())