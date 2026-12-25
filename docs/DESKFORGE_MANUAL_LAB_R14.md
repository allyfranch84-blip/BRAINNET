# R14 — Teste manual do especialista DeskForge

Na conversa principal: menu **+ → DeskForge manual**. Comandos equivalentes explícitos:
- `/deskforge iniciar`: confirmar/reutilizar/iniciar pelo supervisor, sem captura e sem inferência.
- `/deskforge estado`: último estado do supervisor, não prova de geração.
- `/deskforge descrever monitor 1`: só DeskForge, sem fallback OCR/VLM.
- `/deskforge localizar monitor 1 :: botão Iniciar`: uma captura, um POST, ponto em pixels físicos e fração do monitor, sem mover.
- `/deskforge mover monitor 1 :: botão Iniciar`: repetir localização, reobservar uma vizinhança até 41×41 px, mover o marcador próprio não ativante apenas se estável e geometria/conversa ainda conferem. Não move o mouse humano, não clica, não digita, não interpreta código do especialista como ação. Mostra separadamente posição verificada e identidade do alvo não verificada.

A captura permanece no servidor local; respeita desativação de captura, single-flight, RAM, VRAM, cancelamento e prazo. Não reaproveita memória para evitar que teste manual pareça inferência quando não foi. Não permite atuação na conversa de visão (somente leitura). O modo automático permanece separado.
 
## Conflito semântico relatado
"descreva o que está no monitor 1" foi classificado como web_plan e a etapa web falhou. Um objetivo web que contém um sensor físico explicitamente aterrado não pode descartar esse argumento. Reavaliação semântica compacta informativa única, sem executar se não resolver. Não é nova correspondência de frases; o parâmetro é a referência literal do sensor. O menu manual elimina a tradução para diagnósticos independentes.

## Critérios
Testes sintéticos: startup sem imagem, geometria negativa de monitor secundário, coordenadas válidas, diferença de pixels, mudança de chat, resposta inválida, confirmação de posição do marcador, descrição exclusiva quando especialista falha, conflito de plano web. Build da GUI. Validação no Windows com o DeskForge real continua necessária: comparar ponto candidato com controle visível, observar marcador próprio, verificar que ponteiro humano não foi movido e latência real. Não afirmar clique ou identidade com base em ponto.
