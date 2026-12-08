# Missão original do Kernel — matriz de aceitação

Base observada: 43b8c53795946e15713a74fb1b8819663639103d, CI 48001988107 (1103 testes + 13 subtestes por OS, GUI). 
A ordem original do operador tem 12 cenários; não substituir o critério de aceitação por contagem de testes. Esta matriz é diagnóstico, não um recibo de execução. A ordem foi relida nesta rodada. Nenhum dos 12 foi demonstrado no computador do operador nesta sessão.

| ID | Cenário original | Evidência automatizada disponível (suítes da CI acima) | Critério de aceitação nativo ainda pendente |
|---|---|---|---|
| 01 | Abrir navegador | test_kernel_k01_browser_plan, test_kernel_k02_continuation | janela/aba observada e carregamento |
| 02 | Pesquisar assunto | test_browser_composed_context, test_browser_task_lifecycle | consulta solicitada e documento correspondente observado |
| 03 | Pesquisar e selecionar em uma solicitação | test_kernel_k02_continuation, test_kernel_k03_semantic_plan | resultado elegível, despacho único e destino observado |
| 04 | Respeitar anúncios e confirmações | test_kernel_k02_continuation, test_browser_composed_context | bloqueio e nenhuma substituição silenciosa, respeitar política |
| 05 | Abrir interface de chat | test_p59_browser_composer_goal (contrato parcial de serviço/compositor) | interface autorizada observada, sem presumir identidade por URL |
| 06 | Identificar campo | test_functional_field, test_browser_described_field, test_p59_browser_composer_goal | elemento funcional único e revalidado |
| 07 | Preencher e enviar quando autorizado | test_browser_draft_effect, test_browser_task_authority_integration | usar fixture local ou serviço que permita, leitura do rascunho e envio explicitamente autorizado, sem repetição |
| 08 | Observar/verificar resultado | test_kernel_k04_functional_evidence, test_browser_task_authority_integration | evidência independente; distinguir efeito local, entrega e conclusão |
| 09 | Cancelar | test_kernel_k02_continuation, test_browser_task_authority_integration | revogação durante tarefa, nenhum novo gesto; não presumir reversão |
| 10 | Detectar mudança de janela/aba | test_browser_task_lifecycle, test_kernel_k04b_foreground | mudança real impede efeitos dependentes fora de contexto |
| 11 | Recuperar-se de falha | test_browser_task_lifecycle, test_p59_browser_composer_goal (parcial) | falha observada, recuperação limitada sem repetir efeito incerto; replanejamento geral não demonstrado |
| 12 | Reutilizar estratégia comprovada | test_p59_browser_composer_goal, test_pdag_engine, test_rem_procedure_export (parcial) | nova sessão, competência recuperada e revalidada, efeitos observados |

As referências apontam suítes incluídas na CI, não garantem cobertura integral de cada cenário. O SHA de instalação, perfil, modelo, variações linguísticas inéditas e recursos do PC devem constar em recibos de aceitação individuais. Não exigir interação automatizada com serviços externos que não a permitam. Uma fixture local permite verificar o mecanismo de navegador sem enviar mensagens a terceiros, mas não prova generalização a serviços reais. Não registrar credenciais, texto de mensagens ou conteúdo privado. Nenhuma habilitação de perfil ou reinício é decorrência desta matriz.

A primeira missão só pode ser fechada quando os critérios de aceitação relevantes tiverem evidência correspondente e os bloqueios restantes estiverem resolvidos ou explicitamente aceitos pelo operador. Enquanto isso, manter publicação incremental de alterações validadas, sem transformar novas ablações em requisito indefinido de promoção. Prioridades de pesquisa posteriores continuam no CONTINUIDADE.md.


## Execução de aceitação nativa — ordem ao Codex / operador

Esta ordem é um roteiro, não um recibo e não autoriza início de serviço, captura privada, operação em sites que não a permitam ou alteração da instalação. Base de referência operacional anterior 5e8480ff11b1d7f9516c74951cf77bc8a4a207e5 (CI 48088218994 verde). Revisão posterior eb6dbc1b2a2517c589e54237fb11d8659e21a019 acrescenta prazo pós-despacho; verificar CI e HEAD reais antes da seleção de SHA.

1. Inventariar sem escrever: git status --short, git rev-parse HEAD, git branch --show-current em A:\BRAINNET; verificar perfil e modelo existentes com /kernel status e /modelo listar numa sessão já autorizada em execução. Se a instalação divergir do SHA testado, registrar divergência e não presumir atualização. Inventariar processos/listeners existentes; não iniciar nem reiniciar serviços. Não copiar configuração, memória ou credenciais para laboratório. Ler diretrizes obrigatórias.
2. Em checkout isolado do SHA aprovado e ambiente de teste já disponível, executar:
   `python -B -m pytest -p no:cacheprovider -q BRAIN/test_kernel_k01_browser_plan.py BRAIN/test_kernel_k02_continuation.py BRAIN/test_kernel_k03_semantic_plan.py BRAIN/test_browser_task_lifecycle.py BRAIN/test_browser_navigation_receipt_identity.py BRAIN/test_browser_task_authority_integration.py BRAIN/test_kernel_k04_functional_evidence.py BRAIN/test_kernel_k04b_foreground.py BRAIN/test_functional_field.py BRAIN/test_browser_draft_effect.py BRAIN/test_p59_browser_composer_goal.py BRAIN/test_pdag_engine.py BRAIN/test_rem_procedure_export.py`
   Registrar resultados e tempo, incluindo falhas/skip. Não importar kernel completo ou executar scripts de inicialização apenas para obter um resultado verde. Se dependências não estiverem disponíveis, registrar o bloqueio ou solicitar instalação isolada.
3. Para cada cenário 01–12 da tabela, executar manualmente ou em ambiente de teste autorizado, somente com consentimento para o efeito correspondente e sessão dedicada. Usar páginas e mensagens artificiais de teste, sem credenciais nem conteúdo pessoal. Para 01–04 observar uma busca pública autorizada ou fixture de teste equivalente, com resultado elegível, candidato bloqueado e lista que muda; distinguir simulação de WebView2 nativo. Para 05–08 usar uma interface de composição controlada que permita o ensaio, com campo único, leitura do rascunho, envio explicitamente autorizado e confirmação independente pelo receptor da fixture. Não assumir que todos os sites de chat permitem a automação. Para 09–11 testar cancelamento, troca de aba/documento e falha de carregamento em ambiente isolado, sem repetir um efeito incerto. Para 12 repetir uma competência previamente verificada em nova sessão com variação inédita e revalidação de precondições; registrar se houve recuperação real ou nova inferência. Não iniciar serviços adicionais ou fazer restart para demonstrar persistência sem autorização própria. Se não houver fixture/sessão adequada, marcar o cenário BLOCKED, não inventar um resultado.
4. Um recibo por cenário: ID 01–12; SHA instalado; perfil; modelo efetivamente utilizado (ou zero chamadas comprovadas); modalidade (mock/fixture nativa/real autorizada); versão WebView2/OS quando pertinente; precondição; resultado esperado; resultado observado; estado PASS/FAIL/BLOCKED/NOT_RUN; duração; contagem de inferências; despacho observado; efeito confirmado; evidência de contexto e cancelamento; motivo de bloqueio. Usar somente identificadores de teste e categorias de estado, sem URLs privadas, prints de chat, credenciais, mensagens ou conteúdo de controles. Registrar diferença entre efeito local e objetivo global, e limitações da fixture. Não persistir recibos em bancos operacionais nem alterar a política de aceitação para aprovar um teste.
5. Retornar resultados reais dos 12 cenários em tabela, com SHA e limitações; só propor fechamento da missão após evidência de cada critério relevante ou aceitação explícita pelo operador de um bloqueio restante. Se o PC não estiver acessível, retornar NOT_RUN, e não afirmar integração física ou reinício. A próxima missão não depende de retestar indefinidamente contratos já verdes, mas não pode vender a primeira como concluída.


## C4-R01 — registro de fechamento em andamento (08/12/2026)

Base de inspeção operacional 079a678dfff905b7c7651611802b05ec5c9cbdae; cumulativa b8dea73c2010616d1d62200711757f49d380d446. CI da cumulativa ee1142b 48093984420: Windows/Linux/GUI success. A classificação abaixo não promove resultados históricos: nenhuma evidência nativa nova no PC, nenhuma instalação ou reinício. SHA validado por cenário nativo: **não disponível** para todos os 12; referências automatizadas constam na tabela oficial acima.

| ID | Estado nativo | Bloqueio/ensaio independente restante | Proprietário da correção se falhar |
|---|---|---|---|
| 01 | NOT_RUN | aba/janela real observada e carregada | Chat 1 |
| 02 | NOT_RUN | consulta correspondente em fixture autorizada | Chat 1 |
| 03 | NOT_RUN | resultado elegível, despacho único, destino | Chat 1 |
| 04 | NOT_RUN | anúncio bloqueado, sem ação substituta | Chat 1 |
| 05 | NOT_RUN | interface de teste autorizada identificada | Chat 1; Chat 4 GUI |
| 06 | NOT_RUN | campo funcional único, revalidado | Chat 2 percepção/UIA; Chat 1 consumidor |
| 07 | NOT_RUN | rascunho observado e confirmação de envio em fixture | Chat 1 |
| 08 | NOT_RUN | observação independente do efeito e objetivo | Chat 2 evidência perceptual; Chat 1 consumidor; Chat 4 GUI |
| 09 | NOT_RUN | revogação real; ausência de novos gestos | Chat 1; Chat 4 GUI |
| 10 | NOT_RUN | mudança real de documento/aba impede dependentes | Chat 1 |
| 11 | NOT_RUN | falha controlada e recuperação limitada | Chat 1; Chat 2 retenção e feedback |
| 12 | NOT_RUN | nova sessão, recuperação, revalidação, efeitos e chamadas | Chat 2; Chat 1 consumidor; Chat 4 validação |

Atribuições são propostas de encaminhamento, não alteração das responsabilidades centrais. O log Chat 3 não existia na inspeção inicial; foi criado na base b8dea73. Mapa vigente: [FOUR_CHAT_INTEGRATION_MAP.md](FOUR_CHAT_INTEGRATION_MAP.md); Chat 3 é proprietário de inferência/MOAC/HN, Chat 2 de memória e percepção. Confirmar dono atual antes de editar qualquer módulo. Prioridade: utilizar roteiro nativo já documentado, com autorização contextual e sessão controlada; não criar outro protocolo. Atualizar os recibos nesta matriz quando disponíveis. Não exigir serviços externos que proíbam a operação.

## C4 — atualização das evidências controladas (08/12/2026)

O estado nativo dos 12 cenários da tabela permanece NOT_RUN. Estes incrementos **não** substituem o roteiro de aceitação, nem provam uso da instalação A:\BRAINNET. São evidências adicionais para localizar falhas antes da sessão nativa.

| Cenários relacionados | Evidência adicional e SHA | Modalidade / limite |
|---|---|---|
| 04, 09 | 701755c6d60fbe32f8d5a92009b4976730351a75, CI 48097985406 verde | Recepção GUI de autorização/incompleto, teste JS; não comprova bloqueio de gesto real |
| 08, 10 | 519268df6a9a970a84a4323af46760607a8a6727, CI 48097501087 verde | Fence de recibos do navegador; não comprova efeito real ou identidade nativa |
| 08, 09, 11 | 83c33322b3107e144a07b9e4764f8dc4312648e5, CI 48097238727 verde; 916c62d418346e960c04e67c3f1cc5b60abe35d9, CI 48099663600 verde | Streaming e interrupção de fila com operações pendentes, eventos controlados |
| 12 | 03587fcafe0e0a27b64c04ba44946376a0b57bf8, CI 48099421611 verde | P-DAG/SQLite real temporário + trecho AST do Kernel + orçamento real; aquisição sintética, recuperação e invalidação entre instâncias, sem revalidação motora nem economia global |

Pendências de integração concretas: Chat1 aplicar patch de recibos e leitura única do ConceptCortex (ab345284c741c73ac81f3e357c27e6aa22add7ac, CI isolada 48101438951 verde), conferir o consumidor de export REM por versão/digest (handoff Chat2) e ligar competência ao planejador existente sem conceder autoridade. Chat4 incluir testes de recibo após aplicação. Chat3 preservar contagens independentes e demonstrar custo real. Nenhum cenário novo marcado PASS; fechamento exige recibos nativos ou aceitação explícita das limitações pelo operador.

### C4 — evidência nativa parcial hospedada, não aceitação do operador
- Recibo histórico [R01_NATIVE_PERCEPTION_SMOKE_RESULT.json](fixtures/R01_NATIVE_PERCEPTION_SMOKE_RESULT.json), SHA 2d7292d93db48b1f1477d9e97599c7e9359357a2, [run 47989884830](https://github.com/allyfranch84-blip/BRAINNET/actions/runs/47989884830), job native success confirmado. UIA real em janela Win32 descartável, um botão observado, recuperação conceitual sobre conhecimento sintético, banco temporário imutável, zero inferências, 197,918 ms naquele ensaio. Callbacks de autorização/escopo simulados; sem gesto, campo de composição, navegador WebView2, identidade factual ou efeito externo. Evidência parcial relacionada a 06/08/12, **não PASS** de nenhum cenário integral. Não ocorreu no PC do operador.
- Reincorporação do script existente ao job Windows do workflow cumulativo, com dependências já pinadas e sem novo job/serviço. Conferido blob idêntico ao ensaio histórico. Execução do SHA atual ainda pendente; a evidência histórica não é reexecução. Os 12 estados de aceitação nativa no PC permanecem NOT_RUN.

- **Reexecução confirmada:** 495a033ce337c30a8b3e61b8661c088c13d8a2b7, run 48103082449, Windows job 147607360344, step Native UIA to H-MEM smoke success. Recibo do log: PERCEPTUAL_CONCEPT_READY, native_fixture=true, real_uia=true, synthetic_knowledge=true, host_callbacks_simulated=true, 1 botão/1 linha, 244.5784 ms, database_unchanged=true, structural_verified=true, inference_calls=0, action_authorized=false, facts_verified=false, sensitive_absent=true, private_label_absent=true, expected_source=true, expected_phrase=true. Promovido à operacional com expected_sha d77813edfaef96ef0a71bb2346072351d239acac e diff focal conferido. Nenhum dos 12 cenários completos passa a PASS por este recibo; sem WebView2, campo de composição, gesto ou PC do operador.

### C4 — atualização do cenário 12: consumidores de recibos integrados
- Operacional d5aa8df631ef7ac13a090772ab9fc26db45b5995, CI 48104240040 success Windows/Linux/GUI. Patch C1 de recibos e REM aplicado por coordenação e testes incluídos em test_kernel_receipt_consumers.py; validação controlada do caminho real extraído por AST, comparação de origem/versão/digest, rejeição de exportações antigas inclusive com passos idênticos após reaprendizagem. Estado continua PROPOSAL_ONLY sem execução autorizada. Não equivale a revalidação perceptual, despacho ou efeito real da competência em nova sessão. Cenário 12 permanece NOT_RUN no PC.

### C4 — consumidor conversacional real em ambiente Windows controlado
- Preflight isolado 2a083d79e7b7980c4334ca67e1bf349c0254ab8f, run 48105310258, job Windows 147615330672: 2 testes aprovados em 1,30 s. test_function_construction_reaches_daily_chat_without_neural_call percorre send_command e veículo existente com ConceptActivity/CognitiveFocus reais, fontes sintéticas, rede/LLM bloqueados por mock; resposta VEHICLE_READY e zero inferências contabilizadas, sem vazamento do escopo de construção. test_minimal_bridge_persists_and_recalls_public_evidence_without_vsa valida retenção/recuperação conceitual em SQLite temporário, sem VSA inicializada. Host importado de verdade, mas objeto criado sem construtor integral, sem aplicação/WebView2 iniciados, sem modelo real ou efeito motor. Evidência adicional para aprendizagem e cenário 12, não PASS nativo integral. Steps comprovados incorporados ao workflow cumulativo; CI da nova base ainda necessária. Não incorporar gatilho/branch temporária.

### C4 — perda nativa confirmada em fixture hospedada (cenários 08/10/11, parcial)
- d5fcc2aaaaa828368655a1fce498f8bc40b84b1a, run 48106479266, Windows job 147619512972: CI verde nos três jobs. Recibo brainnet.native.context_loss.v1 confirmou own_fixture_terminated=true, native_window_absent=true, raw_status=TARGET_INVALID, concept_status=CONTEXT_OR_MEMORY_UNAVAILABLE (contrato deste SHA), new_scans=0, database_unchanged=true, action_authorized=false, host_callbacks_simulated=true. Recibo positivo anterior da mesma execução: 182.3088 ms, 1 botão, 0 inferências. Testes reais do consumidor de chat: 2 passed in 1.02s no mesmo job. Não é mudança de aba, recuperação de tarefa executada, uso do PC do operador ou aceitação integral. Revisão posterior do Chat2 distingue CONTEXT_CHANGED e fixture C4 ampliada para modelo de mundo; não extrapolar o recibo deste SHA aos candidatos novos.

### C4 — modelo de mundo nativo e perda explícita de identidade confirmados
- 35d3b651364a8c7e9c3899602152c4fd8e025e81, run 48107078718, Windows job 147621625703, CI success nos três jobs. Recibo positivo percepção/H-MEM: 156.8796 ms, um botão, zero inferências, conhecimento sintético, callbacks simulados. Recibo UI world: OBSERVED, graph_present=true, button_count=1, 6.3685 ms, private_label_absent=true, implicit_learning=false, action_authorized=false, database_unchanged=true. Recibo de perda nativa: raw_status=TARGET_INVALID, concept_status=CONTEXT_CHANGED, world_status=TARGET_INVALID, new_scans=0, banco intacto, sem autoridade. Evidência parcial para 06/08/10/11/12, não prova composição de chat, mudança de aba, efeito motor ou PC do operador. Nova extensão do mesmo ensaio para controle Edit nativo em validação: apenas tipo estrutural, não editabilidade/foco/password/identidade de compositor; nenhuma leitura de valor, preenchimento ou envio. 12 NOT_RUN no PC mantidos.

### C4 — identificação estrutural de campo de edição nativo confirmada (cenário 06, parcial)
- df1e52d2ff5d9d9472792a2d7b2a63662e49d09f, run 48108177572, Windows job 147625562121, CI success três jobs. Recibo percepção/H-MEM: 257.5403 ms, row_count=2, button_count=1, edit_count=1, sensitive_absent=true, edit_sensitive_absent=true, zero inferências, banco intacto. Recibo UI world: OBSERVED, graph_present=true, button_count=1, textbox_count=1, structural_edit_only=true, edit_sensitive_absent=true, 14.4549 ms, private_label_absent=true, implicit_learning=false, action_authorized=false, database_unchanged=true. Perda da janela própria: TARGET_INVALID / CONTEXT_CHANGED / TARGET_INVALID, new_scans=0. Promovido c5edd8e→df1e52d por fast-forward com expected_sha; diff restrito à fixture e dois documentos. Não demonstra editabilidade, foco, campo de chat, envio, efeito motor ou operação no PC. 12 NOT_RUN nativos no PC permanecem.

### C4 — consumidor de solicitação do navegador confirmado (cenários 01/02/05, parcial)
- 1f647b24cf2e10e3ce7943c37bbd55980e129792, run 48108802743, Windows job 147627810799, 5 passed in 0.83s no step Actual Kernel browser request boundary, três jobs success. BrainnetBridge real headless com fixture controlada, pedido de aba sem processo externo, página inicial, esquema inválido e ausência de host. Nenhum carregamento/navegação nativa, página externa, gesto ou efeito de destino demonstrado; não marcar cenário integral PASS. Promoção fdc0e23→1f647b2 com expected_sha e diff focal. 12 NOT_RUN no PC do operador.

### C4 — diário de experiências em regressão cumulativa (cenário 12, parcial)
- f9831a664843c9684006db4d1bbfbaa89988952b, run 48109313727, Windows job 147629650170 e Linux/GUI success. Inclui suíte test_experience_journal de quatro casos e validação cumulativa de sequência do C2: produtor GHRR e SQLite temporário reais, adaptador de efeito controlado. Não comprova reutilização motora em contexto novo. Nova fixture de classificação funcional de campo em branch isolada review/c4-native-functional-preflight-b99c0f3, SHA 71910a551e2ebb138eb8b5b3b3f7fe122a01ddbc, run 48110486958 pendente: rótulos nativos sintéticos, leitura UIA de janela própria, sem preenchimento, foco, envio ou autorização. Não confundir com integração comprovada; 12 cenários NOT_RUN no PC.
