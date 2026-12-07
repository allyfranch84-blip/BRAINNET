# K01 — continuação supervisionada, candidato
Base: 94f434add2907ae74c5e0285d8bab4a68542ef36. Branch operacional: review/moac-integracao-cotidiana.
Documentos lidos: AGENTS.md, leia antes.md, diretriz central.md, WAVES.md, docs/MCOA_WAVES_INTEGRATION_R10.md, docs/PUBLIC_RESEARCH_CHECKPOINT_R14.md.

## Auditoria focal
- ASYNC_AUTHORITY_REQUIRED em _contextual_site_navigation: proteção necessária, falta contrato assíncrono central. Mantida.
- browser_tab cancela BrowserGoalSequence residual: proteção legada necessária enquanto a sequência não possui concessão central. Polling continua apenas observacional; não cancela o novo plano pendente. Não reativar a sequência antiga.
- browser_task_plan.resume: componente existente e parcialmente integrado; antes agrupava search+follow_result no adaptador bloqueado. Agora separa as etapas.
- stop_execution e workspace_chat_activate: lacuna de invalidação de plano suspenso; corrigida. Ações manuais de navegação e troca explícita de aba revogam plano; polling não autoriza.
- Perfil mínimo: P-DAG, REM, ontologia, router e índice situacional não inicializados; não ligar todos indiscriminadamente. Visão/foveação sob demanda existente, observador/perceptual_present opcionais; integração ampla e inventário completo ficam pendentes.
- Orçamento e autoridade: comando atual continua obrigatório; plano não carrega token. TTL 240s; comprovante de navegação 45s existente. Identidade de conversa/aba/geração/URL revalidada. Interrupções não repetem efeitos.
- O ordinal em contexto de pesquisa refere-se aos resultados visíveis com cabeçalho; não se muda silenciosamente para outro candidato em caso de anúncio ou ambiguidade. Adaptação usa o resolvedor e motor existentes, sem novo parser.

## Incremento
O Kernel chama begin_grounded_search a partir da rota composta existente. GoalFrame, índice, task_id, contexto e recibos ficam na fila existente, em memória. A pesquisa inicial é solicitada; só o recibo de documento carregado permite retomar a seleção com o comando explícito "continue o plano". Se a pesquisa já estiver carregada e comprovada, ambas etapas podem ocorrer no mesmo comando. Não há nova autoridade persistente, worker automático, novo armazenamento ou alteração na memória/WAVES. A conclusão global não é declarada; carregamento incerto e escolhas exigem supervisão. A escolha de anúncio continua separada, com as guardas existentes.

## Validação e próximos passos
Workflow focal proposto para Linux/Windows com dependências fixadas e sem input físico. Resultado a consultar no SHA candidato; não presumir aprovação, instalação ou reinício. Clone no ambiente do chat bloqueado por resolução DNS github.com. Testes usam autoridade real e adaptadores nativos simulados, não provam interação com WebView2.
K02: criar concessão de tarefa restrita na autoridade central (em coordenação com P63), prazo, contexto, cancelamento, ação única, revalidação e consumidor real; testar sem ampliar autoridade do shell. K03: continuação automática, evidências e verificação do destino inclusive carregamento posterior, sem repetição. K04-K07: integração e contratos de evidência, sem modificar memória. Nenhum deploy local confirmado.
