# P58 — auditoria e organização cognitiva temporária

Branch: `codex/p58-organizacao-cognitiva`.

## Inventário

- Raiz Git confirmada: `A:\BRAINNET`.
- Branch de trabalho criada sobre `01fbd74b`.
- `rg --files`: 664 arquivos na árvore versionada/visível da raiz e 492 sob
  `BRAIN` no levantamento inicial.
- O analisador AST encontrou 673 arquivos Python sob `BRAIN` (incluindo
  checkpoints e material histórico), muitos artefatos que não fazem parte do
  caminho ativo.
- Inventário incremental de `BRAIN` com prazo de 8 s: 1.186 arquivos
  processados, 190 grupos de hashes repetidos, 8.097 ms, interrupção cooperativa.
  A presença de checkpoints, `development_logs`, caches e arquivos binários é a
  causa principal da varredura longa.
- Arquivos sensíveis ou persistentes identificados: bancos SQLite/WAL/SHM,
  perfis, modelos, `VENV`, `.env` e ferramentas. Permaneceram intocados.

## Mapa funcional proposto

| Área | Componentes existentes | Decisão |
|---|---|---|
| Núcleo | `BRAINNET.py`, `brainnet_kernel.py`, `cognitive_orchestrator.py` | manter caminhos atuais |
| Percepção/atenção | `perception_eye.py`, `vision_eye.py`, `visual_attention.py`, `ui_*` | reutilizar; sem mover |
| Memória/aprendizagem | `hmem_engine.py`, `pdag_engine.py`, `semantic_concepts.py`, `ui_interface_learning.py` | proteger bancos e índices |
| Planejamento/verificação | `motor_intent.py`, `causal_trajectory.py`, `cybernetic_verifier.py` | manter por dependências dinâmicas |
| Comunicação | `council/playwright_*`, extensão, bridges | separar apenas em inventário |
| Testes | `test_*.py`, `teste_*.py` | não executar testes físicos |
| Documentação | relatórios e `leia antes.md` | movimentação adiada para evitar links quebrados |

## Alterações realizadas

Nenhum arquivo preexistente foi movido, excluído ou reescrito. Foram criados
somente este relatório e `BRAINNET_P58_ORGANIZATION_DECISIONS.json`. O
`cognitive_file_organizer.py` existente foi reutilizado para cache, orçamento e
cancelamento; não foi criado um organizador paralelo.

## Riscos e próximos passos

Há 87 referências a processos, caminhos absolutos ou subprocessos sob `BRAIN`.
O grafo estático não prova carregamentos dinâmicos, imports condicionais ou
referências de scripts. Os três arquivos locais não rastreados com atuação ou
varredura continuam fora do versionamento. A próxima mudança segura é separar
relatórios em uma área documentada usando o plano dry-run, depois validar todos
os links. Código só deve ser movido após teste de import e regressão focalizada.
