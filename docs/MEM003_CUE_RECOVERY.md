# MEM-003 — Recuperação por pistas conceituais
Chat 4 / memory. Base 13b8fe780ce6c3d38b3b5a82169cbefedc3b6fa5. Usuário aprovou sequência de incrementos. Código experimental apenas.
## Implementação
- cue_probe.recover seleciona a âncora indexada menos numerosa entre sujeito/objeto, com até 8 pistas e 32 linhas por consulta. Se todas estiverem saturadas, SEARCH_INCOMPLETE. Confirma todas as pistas sobre uma mesma reconstrução MEM-002, verifica fonte e digest, conserva direção/polaridade/escopo. Ausência, ambiguidade e fonte indisponível são distintos.
- Recupera recibo por identidade de fonte e chave da reconstrução; não exige que usuário forneça episode_id. Se múltiplas reconstruções forem compatíveis, devolve somente metadados de candidatos, sem escolher automaticamente. A pontuação FHRR usa papéis P61 e o bundle de relações recuperadas, serve exclusivamente para ordenar candidatos já compatíveis, não é busca semântica aproximada global, nem confiança factual.
- Nenhuma escrita operacional, inferência LLM, nova tabela ou mudança de contrato BRAIN/. A busca pressupõe banco experimental isolado sem writers concorrentes. Limite de busca não prova inexistência global. A pista ainda é uma identidade anotada, não linguagem natural ou percepção livre.
## Evidência executada
Linux, Python 3.13.5, SQLite e FHRR 10000D reais. DNS GitHub indisponível no container, então trechos específicos do SHA-base foram reproduzidos localmente via conector e conferidos com FNV-1a sobre caracteres, não checkout completo. Linhas inclusivas, concatenadas por duas quebras e newline final:
- BRAIN/moac_conceptual_memory.py 1–111,156–257,377–393: b2f2ed1d.
- BRAIN/hmem_engine.py 1–131: 3389d61a.
- BRAIN/abstract_understanding.py 1–55,96–144,179–189: 84e65489.
- BRAIN/hyperdimensional.py 1–167: 18d976bd.
MEM-002 reconstructive_probe.py blob ef33a812c77dd774c0124c3f3879a71f0f375ad1 exato.
Comando: NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pytest -q test_cue_probe.py
Resultado final: 10 passed in 1.17s (suíte aquecida; execução anterior 2.17s). Testes incluem fechamento/reabertura SQLite no mesmo processo, nova instância H-MEM, idempotência de ingestão, identidade de fonte, múltiplas pistas, negação, isolamento, não cruzar episódios, saturação, corrupção e remoção sintética, modalidade visual indisponível e áudio futuro. Código e teste remoto conferidos com blobs locais: ae0c1744c3255dd2d7450d612a39468ba574792a, 16b24d9d22d911cd616392a3d2186f11c3c2b11a.
Não é regressão integral, novo processo ou teste Windows; nem benchmark p50/p95, qualidade perceptiva, reconstrução visual real, generalização autônoma, ou uso no chat. As relações foram fornecidas pelo teste.
Para reprodução em checkout integral isolado: PYTHONPATH=BRAIN python -m pytest -q benchmarks/memory/test_cue_probe.py. Requer dependências do projeto. Solicitar QA/P63 repetir, inclusive MEM-002 visual real.
## Próximo
Recuperação por pistas aproximadas com calibração e abstenção, conclusão parcial de estruturas sem gravar hipóteses como lembranças, reconstrução visual real, avaliação independente e ligação ao consumidor P63. Não entrar automaticamente no CUT-P63-01. A aprovação do usuário é de implementação, não dispensa gate de release.
