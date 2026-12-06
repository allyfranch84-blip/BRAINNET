# Fundação VibeOS — integração orientada a eventos

Base operacional: 88a7ab49cb7489df5add601ca1cdf8e3153e9c83. Branch isolada de P63/P63.1, sem alteração da main ou da branch operacional.

## Primeiro incremento

Adapta o princípio de despertar por evento, inspirado em DimitriFourny/vibeOS (MIT), ao observador opt-in existente. O evento `aios:task` já emitido pelo caminho cotidiano sinaliza atividade sem transferir texto ou payload. O trabalhador mantém fallback periódico, coalescência por Event, intervalo mínimo de 5 segundos e cancelamento. O observador segue passivo, sem OCR, captura, VLM, clique, escrita ou autorização adicional. Não é captura contínua nem deliberação autônoma. A política de recursos continua sendo a existente.

## Próximas fatias (não implementadas)

- Consolidar contratos de ferramentas em action_registry/capability_lab; inspiração: caffeinum/vibeOS web/tools.js (MIT). Não duplicar catálogo ou conceder autoridade por descoberta.
- Auditar mission_manager/mission_executor e recibos reais; inspiração: DimitriFourny/vibeOS libs/agent/src/agent.rs. Estados explícitos de deliberação, autorização, execução, efeito, objetivo, cancelamento e recuperação. Só promover habilidade verificada ao P-DAG.
- Auditar runtime de artefatos, persistência e isolamento de benis-me/VibeOS; conectar ao MOAC e H-MEM sem LLM por atualização de UI. Não executar código gerado fora de isolamento e autorização.
- Integrar sinais UIA/DOM e mudanças regionais somente após medir ruído, latência e custo. Preservar fallback e backpressure; não confundir evento com evidência factual.

Referências: https://github.com/DimitriFourny/vibeOS ; https://github.com/caffeinum/vibeOS ; https://github.com/benis-me/VibeOS . Implementação original em Python; nenhum código externo copiado.

## Validação requerida

`python -m pytest BRAIN/test_adaptive_observer.py -q` e regressão de chat/kernel em ambiente de teste. Testes de contrato acrescentados para coalescência, limite, fallback, parada, e conexão com evento sem GUI. Validação real no Windows e medição de latência/CPU pendentes. Não declarar deployment, reinício ou ganho comprovado sem recibos.

## EVT-002 — ciclo de vida da fila cognitiva do navegador

Adaptação interna de `browser_task_plan.resume`: PROPOSED → EXECUTING → NAVIGATION (quando necessário) → EXECUTING → recibo terminal. O consumidor é único por plano; interrupção invalida a fila para impedir repetição de efeito incerto. Falha terminal ou cancelamento de navegação não depende de aba carregada. Substituição de plano interrompe a fila antiga nas fronteiras observáveis; não cancela retroativamente adaptador já em execução. Nenhuma nova autoridade, operação, chamada LLM, acesso a site ou execução de fundo. O contrato GoalFrame e os verificadores existentes são preservados; a integração transversal depende de revisão P63/governança. Testes de contrato em `BRAIN/test_browser_task_lifecycle.py`; execução integral pendente. A fila ainda exige continuação humana quando a GUI monta; não autoriza retomada automática de efeitos.

Roteiro: (1) eventos de observação e cancelamento com deduplicação e backpressure; (2) catálogo compartilhado de capacidades, sem duplicar action_registry; (3) reutilização de procedimentos somente mediante recibos/P-DAG; (4) interfaces persistentes com isolamento e testes gráficos; (5) versionamento de habilidades com Memória; (6) ambiente virtual descartável; (7) avaliar kernels Rust específicos com Rust/performance, sem importar o SO ARM64.

### EVT-002.1 — evitar espera redundante em pesquisa já observada

A fila reconhece o recibo existente `ALREADY_LOADED`/`DESTINATION_LOADED` somente com contexto nativo carregado e `same_search` verdadeiro, sem ordinal. Elimina uma continuação humana redundante; não confunde pesquisa com identidade de serviço ou entrega de mensagem. Não dispensa autorização. Testes adicionais de caminho positivo e contexto incompatível; regressão integral Windows pendente.

Validação do primeiro incremento a6a9170: sete testes passaram (0,007 s) em Linux, executando a seção `resume`/`_resume_locked` cujo checksum FNV-1a corresponde ao trecho remoto (`4b313140`), arquivo de testes com blob SHA `031de9b6a22d34e07750f6835cc41e1c9a6e23b6`; imports e autoridade simulados. Sem clone GitHub no ambiente de teste, sem execução do módulo integral, sem WebView2 ou benchmark de latência operacional.
