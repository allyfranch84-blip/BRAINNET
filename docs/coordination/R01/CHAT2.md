# BRAINNET — R01 / CHAT 2

Estado: PARTIAL — incremento entregue, pronto para revisão e regressão conjunta; não validado em runtime.
Base comum: `8ad04257c322e3694f958f66afafa64598f7371a`.
Commit do código e testes: `4ff3583718ac96d7b2e3035d8adb0476c2bc8349`. O HEAD final inclui este log (consultar ref `round/R01/chat-2`).
Escopo: M01/M02/M19/M20 parcialmente; M03 auditado, sem promoção integral.

## Alterações
- BRAIN/moac_conceptual_memory.py: ConceptualIndex.recall_evidenced(scope, value, *, role, limit=16, source_kind=None).
- BRAIN/hmem_engine.py: HMemEngine.recall_concept delega ao índice do MESMO SQLite por conexão read_only=True.
- benchmarks/memory/test_shared_concept_recall.py: seis casos de integração em SQLite temporário.

Sem novo banco, schema, migração, inferência ou alteração automática do conteúdo. Limite 1..31 com uma linha sentinela; estados CANDIDATES, TRUNCATED, NO_MATCH. Unidade e fonte existentes permanecem identificadas; evidência recuperada com guardas de integridade do índice. Identidade semântica, fatos e autorização permanecem falsos. A busca é lexical por papel e escopo, não resolve polissemia. Falhas de fonte ou banco propagam, sem fabricar resultados. Query e evidence usam conexões separadas: não há snapshot transacional único; se a evidência sumir/corromper, falha fechada. Não é autorização de acesso a um escopo.

## Testes e evidência
- 13 casos locais passaram (0,07 s): método recall_evidenced reproduzido no ambiente Linux com doubles explícitos de query/evidence e normalização; truncamento, ausência, evidência indisponível/corrompida, rejeição de limites/papéis inválidos e índice gravável. Não equivalem a testes do repositório integral.
- Seis casos novos versionados, NÃO executados no checkout: transferência entre dois consumidores do mesmo SQLite, isolamento de escopo/papel, filtro de fonte, truncamento, corrupção, rejeição de índice gravável e ausência de inicialização (algumas verificações agrupadas).
- Clone/ls-remote falhou por DNS (Could not resolve host: github.com). Connector GitHub permitiu ler/escrever apenas. Não houve execução real Windows, FHRR, MEM-001..007 ou testes de regressão nesta rodada.
- Reproduzir na raiz (Linux): PYTHONPATH=BRAIN python -m pytest -q benchmarks/memory/test_shared_concept_recall.py
- Windows PowerShell: $env:PYTHONPATH="BRAIN"; python -m pytest -q benchmarks/memory/test_shared_concept_recall.py

## Contratos e solicitações
Chat 1: no consumidor autorizado do Kernel, reutilizar o HMemEngine existente, chamar memory.recall_concept(scope, label, role="subject") somente para contexto de planejamento. Escopo deriva do contexto/autorização, nunca de texto não confiável; não criar H-MEM só para essa consulta. Tratar NO_MATCH, TRUNCATED e exceções explicitamente; jamais transformar propostas em ação ou verdade. Não é necessário ativar perfil completo. Se testes falharem, isolar o incremento ou corrigir antes de publicar. Nenhuma edição do Kernel pelo Chat 2.
Chat 3: consumidores independentes podem usar ConceptualIndex(db_path, read_only=True).recall_evidenced com escopo autorizado; não confundir igualdade lexical com identidade de objeto. Não há ainda aquisição perceptiva automática, nem associação audiovisual. Rótulos de host nos testes não são percepções reais.

## Limitações e próxima rodada
MEM-001..007 continuam no laboratório; não remover a guarda hmem_test.db, não habilitar consolidação destrutiva, nem migrar o banco real por presunção. O contrato não cria identidade conceitual global, não vincula automaticamente episódios a unidades e não substitui as rotas públicas existentes do MOAC. Próximo incremento: identidade contextual e ligação episódica explícita com origem preservada, após R01 integrada. Nenhuma alteração na operacional, supervisor, GUI, P-DAG ou demais branches. Não iniciar R02 até fechamento conjunto.
