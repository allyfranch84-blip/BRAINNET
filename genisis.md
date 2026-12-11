# GÊNESE
A visão deixa de esperar por uma pergunta: um presente visual periférico começa a ser atualizado por mudanças, enquanto o restante do sistema permanece livre.

## Integração operacional — início automático
- O perfil experimental supervisionado habilita GÊNESE ao iniciar o Kernel; os demais perfis requerem BRAINNET_GENESIS_AUTOSTART=1. Opt-out explícito: BRAINNET_GENESIS_AUTOSTART=0 antes de iniciar o supervisor.
- DISPLAY1 apenas, aguarda observação de geometria por até 30 s, respeita allow_capture; 2 FPS alvo máximo em repouso, 1 FPS após seis amostras sem diferença, 0,5 FPS com tarefa ativa; intervalo também limitado pelo custo medido (sem fila nem rajadas). Não há promessa de FPS real.
- O modo automático permanece até parada, revogação, perda de validade da geometria ou encerramento do Kernel; não migra para outro monitor. /visao continua status e /visao continua parar. Ensaio manual mantém 1–60 s, 1–120 FPS, exige parar sessão anterior antes.
- Apenas diferenças de amostras reduzidas 160×90 em memória; sem LLM, OCR, gravação, envio ou autorização motora. A integração não demonstra compreensão semântica contínua. Teste físico Dell pendente.
