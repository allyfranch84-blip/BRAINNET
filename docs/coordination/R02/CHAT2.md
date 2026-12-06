# BRAINNET — R02 / CHAT 2
Estado: PARTIAL — incremento encerrado e disponível para integração; runtime não verificado.
Base comum: b211b60ec1063443150ff593cdfc932a46e96706. Branch round/R02/chat-2. Código 7c8e1f200c4c262477f675a95616a17d00b9edcb; testes ebda8baff509e6abfb2f57db6fe87ddd909901f7; HEAD final inclui este log.
R01/CHAT1, CHAT2, CHAT3 e INTEGRATION lidos. M01/M02/M04/M11/M19/M20 parcialmente trabalhados; M08 não alterado (FHRR existente, sem nova associação testada).

## Alterações e contrato
- BRAIN/hmem_engine.py: index_episode_proposal(episode_id, proposal, *, excerpt, subject_label, object_label) aceita Proposal P61 já existente com Relation e Observation. IDs contextuais normalizados em subject/object são fornecidos pelo host (ex.: porta:fisica versus porta:rede), rótulos separados nos papéis subject_label/object_label; preserva modalidade, referência de evidência, polaridade e episódio. Exige episódio preexistente com session_id == relation.scope; rejeita semantic-public. Persiste proposta no ConceptualIndex existente, sem novo banco/schema ou episódio. Não executa reconhecimento, captura, verificação ou autorização.
- recall_episode_concepts(scope, value, *, role, limit=16) reutiliza recall_concept R01; roles permitidos subject/object/subject_label/object_label/episode. Mantém CANDIDATES/TRUNCATED/NO_MATCH, retorna propostas com evidências e verifica existência/escopo do episódio. Não escolhe sentido; diferentes IDs podem compartilhar um rótulo. Não retorna payload do episódio.
- benchmarks/memory/test_r02_episode_concepts.py: cinco testes para SQLite real temporário, incluindo repetição idempotente, sentidos distintos, modalidades, isolamento, polaridade, vínculo ausente e reabertura.

## Testes
14 passed em 0,08 s no Linux, pytest: dois métodos exatos copiados do conector (3993 caracteres, FNV-1a 2879039245; blob hmem_engine.py 9a2f10a5561792b1676e1762dcd8e0f2483a4628), executados com doubles explícitos de Proposal, índice e episódios. Casos: transferência entre IDs, escopo, ausência de episódio, tipos, IDs/rótulos/excerpt inválidos, polaridade, vínculo removido, truncamento e papel inválido. Não é teste de SQLite ou dos módulos completos. Teste novo blob 1f669a64f319a3030b8b4b1de153c2a18900d3c7 não executado: git ls-remote falhou novamente por DNS. Sem runtime Windows, FHRR, MEM-001..007 ou regressão integral.
Reproduzir no checkout Windows: $env:PYTHONPATH="BRAIN"; python -m pytest -q benchmarks/memory/test_shared_concept_recall.py benchmarks/memory/test_r02_episode_concepts.py

## Integração
Chat 1: consumir recall_episode_concepts apenas quando existir instância H-MEM e escopo autorizado. CANDIDATES são propostas, não fatos nem permissão. Não escolher sentido por coincidência de rótulo; diante de ambiguidade/truncamento, manter hipóteses ou pedir evidência. Tratar exceções. Nenhuma ativação automática necessária.
Chat 3: produtor perceptivo pode entregar Proposal(Relation(subject_id, predicate, object_id, scope, negative), Observation(modality, evidence_id)) ao host. Só o host autorizado decide se há episódio existente, IDs contextuais e trecho permitido para persistência. Recibo de sensor sozinho não basta. Nenhuma captura/escrita automática autorizada; não armazenar conteúdo privado por padrão.
Nenhuma alteração no Kernel, sensores, GUI, supervisor, P-DAG, branch operacional ou demais branches.

## Limitações / próxima rodada
IDs são declarações do host, não descoberta autônoma; não há namespace global, aliases validados, desambiguação automática, analogia ou FHRR novo. Não é fronteira de autorização. Verificação do vínculo e ingestão/recall não são uma transação única; episódio removido pode deixar vínculo órfão, recusado na recuperação. O filtro de referência é posterior ao limite da consulta R01, por isso TRUNCATED pode conter poucos/zero candidatos; não significa inexistência. Nenhuma promoção de MEM-001..007 nem migração de banco real. Próximo: abstração/associação hiperdimensional calibrada com evidências e abstenção, após fechamento R02. Não iniciar R03.
