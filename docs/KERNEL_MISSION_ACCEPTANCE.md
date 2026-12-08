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
