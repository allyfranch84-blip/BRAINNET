# P58.4 — organização modular incremental

## Linha de base

A seleção P54.6D disponível foi executada com:

`python -m pytest -q BRAIN/test_p54_archive_research.py BRAIN/test_p54_runtime_readonly.py BRAIN/test_p54_resource_vision.py BRAIN/test_p54_conversation_quality.py`

Resultado: **21 passed** em 2,35 s. A expectativa histórica de 81 testes não
está reproduzível pelos arquivos presentes; isso foi registrado como diferença
de baseline, não como sucesso oculto.

## Grafo e classificação

A análise AST encontrou 345 módulos e 767 dependências estáticas internas.
`BRAINNET.py` é o ponto de entrada e acopla conversação, percepção, memória,
atuação, inferência e manutenção. O ciclo `causal_trajectory → concept_cortex
→ causal_trajectory` foi confirmado. Imports dinâmicos e plugins exigem
instrumentação em runtime antes de qualquer movimentação.

Classificação inicial:

- núcleo: `BRAINNET.py`, `conversation_router.py`, `intent_grounding.py`;
- percepção: `perception_eye.py`, `visual_attention.py`, `foveal_readout.py`,
  `uia_chat_readonly.py`;
- memória/aprendizagem: `hmem_engine.py`, `memory_recall.py`, `experience_journal.py`;
- atuação/verificação: `actuator_bridge.py`, `effector.py`, `execution_authority.py`;
- ferramentas/diagnóstico: `p1_uia_diagnostic.py`, `memory_readonly_audit.py` e testes.

## Organização executada

Nenhum módulo Python foi movido: os candidatos possuem imports cruzados,
carregamento dinâmico ou são usados por scripts de inicialização. A decisão
evita quebrar caminhos e mantém a percepção foveal independente de UIA. O grafo
foi armazenado em `docs/architecture/BRAIN_DEPENDENCY_GRAPH.json`.

## Verificação

- Suíte P54.6D: 21 aprovados.
- UIA/comandos: 32 aprovados e 15 subtestes (baseline anterior).
- Build Vite externo: aprovado (aviso de chunk grande).
- `git diff --check`: aprovado.
- Nenhum atuador, serviço, banco ou modelo foi iniciado.

Próximo lote seguro: instrumentar imports dinâmicos e criar contratos de
compatibilidade para um único módulo auxiliar, antes de qualquer `git mv` de
Python.
