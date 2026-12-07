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

## Auditoria complementar do Kernel (base 94f434a)
| Ponto | Classe | Encaminhamento |
|---|---|---|
| Inicialização 195–228 | existente não inicializado / escolha de recursos | P-DAG, REM, ontologia, router, situação e registry; K06, preservar escopo do chat de memória |
| start 430–474 | opcional / recursos | observação adaptativa e presente perceptual por flag; telemetria/REM ausentes no mínimo |
| 759–830, 895–1093, 5245–5454 | rotas existentes condicionais / orçamento | inferência e geração local já existem no mínimo; mensagem histórica de inferência não inicializada não é inventário atual |
| 1965–2460 | capacidades parciais / segurança | motor semântico e propostas físicas por flags; MINIMAL_ROUTE_UNRESOLVED protege rotas sem contrato; não remover globalmente |
| 6359 | não inicializado | skill_loader indisponível no mínimo |
| 6374, 6898 | segurança | confirmação física limitada ao perfil/flags |
| 7601–7685 | legado de ciclo de vida / isolamento | porta, título e shutdown mínimo; não alterar nesta rodada |
| UIA/VLM/DOM | integração parcial | K04 verificar papel funcional e evidência do alvo; K06 ativação sob demanda |
| BrowserGoalSequence | existente não integrado, proteção necessária | reavaliar após K02, não conceder autoridade via polling |
Inventário focal do arquivo principal, não prova auditoria de todas as dependências do repositório. Nenhuma hipótese é permissão.
## Evidência da primeira revisão
SHA 6470c5702ec22db1b73e11cda771153ccdb502b4: workflow 47942068800, 40 testes + 4 subtestes aprovados em cada runner Linux/Windows, compile passou. Sem import completo do Kernel Windows, hardware, UI, LLM real ou teste do supervisor. Segunda revisão adiciona proteção contra substituição concorrente antes de resume, revogação durante construção, declaração explícita goal_verified=false, teste de pesquisa previamente carregada e teste do método de proteção extraído do código real por AST. Resultado da segunda revisão deve ser consultado independentemente.

## Revisão validada e reconciliação
Código ef3345997656b90f700e92908aec0af228d3069e: workflow [47942487091](https://github.com/allyfranch84-blip/BRAINNET/actions/runs/47942487091), Linux 44 testes + 4 subtestes (1.10s), Windows 44 testes + 4 subtestes (2.65s); compilação aprovada, nenhuma falha. Autoridade e tracker reais, adaptadores simulados, método de proteção extraído por AST; sem UI, hardware, LLM ou teste integral.
HEAD avançou oito commits D2 durante os testes: f1b9d7112bf5238f2ea35277a9868d49780d6089. Único arquivo comum BRAIN/BRAINNET.py; cinco hunks K01 aplicados por contexto exato e comparados com original. Alterações D2 de pesquisa e orçamento preservadas. Nova execução focal e teste D2 obrigatórios no SHA reconciliado antes de publicar.
Supervisor força mínimo=1, gestão inferência=0, propriocepção global=0, observador adaptativo=0, controle=0; presente perceptual default=1. Não desabilitar guardas globalmente.
Próxima K02: concessão assíncrona restrita central, sem autoridade por polling; K01 ainda requer auditoria exaustiva e demonstração no navegador real. Nenhum deploy local confirmado.
