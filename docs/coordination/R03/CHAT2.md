# BRAINNET — R03 / CHAT 2

Estado: PARTIAL — incremento encerrado, revisável para integração; runtime pendente.
Base comum: d52e1c4bc259f34fa15c58ee26d58fc41ca90e71. Branch round/R03/chat-2.
Código d0b08fa7518858cdaaecf684f7bdcca7bc827fd4; testes 6ded77f9b3d27cc3f28cb5e2821e794dfed42ade; HEAD final inclui este log.
Logs R02/CHAT1, CHAT2, CHAT3 e INTEGRATION lidos. M08/M09/M10/M13 parcialmente trabalhados; M12 não concluído.

## Alterações
- BRAIN/concept_structural_analogy.py: compare_concepts(memory, scope, target, source, *, limit=16) reutiliza H-MEM.recall_episode_concepts da R02 e motor FHRR existente (memory.vsa). Compara dois IDs contextuais explicitamente escolhidos pelo host, mesmo escopo. Sem novo banco, esquema, LLM, cache persistente ou escrita.
- Assinatura associa a tupla predicado/objeto/polaridade por binding e bundle de features distintas, omitindo o sujeito para comparar propriedades. Similaridade FHRR consultiva, não é probabilidade, não decide hipótese nem confirma identidade. Sem limiar de similaridade calibrado. Exige pelo menos dois pares positivos exatos compartilhados; deduplica âncoras, abstém se truncado, sem dados ou polaridades incompatíveis. CONFLICT indica incompatibilidade para transferência, não contradição lógica entre sujeitos distintos.
- Até oito hipóteses positivas de relações presentes na fonte e não recuperadas no alvo; preserva IDs de unidades fonte e evidências das âncoras. Ausência na recuperação não implica inexistência da propriedade. Nenhuma hipótese admitida como fato, ação ou memória automaticamente.
- benchmarks/memory/test_r03_structural_analogy.py: 11 casos focais.

## Testes efetivamente executados
Linux, OPENBLAS_NUM_THREADS=1 python -m pytest -q: 11 passed in 0.22s. Arquivos novos reproduzidos exatamente em /tmp e conferidos via git hash-object: 92559ce9734c74aea26dabf20155b5da529c8d4b (código), d554243a14a774264c91480ed501b51d4107ec74 (testes). Normalização e PREDICATES copiados da base; FHRR com construtor e generate_vector/bind/bundle/similarity reproduzidos do código original, NumPy real 10000D, HAS_NUMBA=False; memória sintética MemoryFixture. Não é checkout integral nem teste H-MEM SQLite, Numba ou Windows. git ls-remote falhou por DNS nesta rodada.
Reproduzir no checkout Windows: $env:PYTHONPATH='BRAIN'; python -m pytest -q benchmarks/memory/test_r03_structural_analogy.py benchmarks/memory/test_r02_episode_concepts.py benchmarks/memory/test_shared_concept_recall.py
Não houve calibração em corpus independente, benchmark de latência operacional, avaliação de generalização, nem confirmação local.

## Integração
Chat 1: import from concept_structural_analogy import compare_concepts; chamar somente para H-MEM existente, escopo autorizado e dois IDs contextuais selecionados independentemente. Tratar erros de recall, TRUNCATED, CONFLICT, INSUFFICIENT_EVIDENCE, NO_NEW_RELATION e HYPOTHESES. Hipóteses são material para investigação/reobservação, não objetivos executáveis. Não ativar automaticamente nem inferir permissão a partir do texto.
Chat 3: IDs de categoria ou recibos perceptivos não resolvem identidade de objeto; só utilizar propostas após os pré-requisitos da R02. Nenhuma captura, admissão ou ação nova autorizada.

## Limites e próxima rodada
Não é analogia estrutural de grafos arbitrários: objetos/predicados das âncoras precisam coincidir exatamente, sem mapeamento relacional abstrato ou descoberta global de candidatos. A regra de duas âncoras é heurística não calibrada; relações distintas podem compartilhar atributos e produzir hipótese incorreta. GHRR e QFHRR não alterados, categorias não promovidas, MEM-001..007 não promovidos. Nenhuma edição de Kernel, sensores, GUI, supervisor, P-DAG, dados reais, branch operacional ou demais branches. Próximo: memória reconstrutiva (R04) após integração conjunta. Não iniciar R04 nesta entrega.
