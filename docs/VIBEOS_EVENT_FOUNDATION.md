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
