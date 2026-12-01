# P53 — organização cognitiva de arquivos

Branch: `codex/p53-cognitive-file-organization`, base `3f9be71`.

Implementado em `BRAIN/brain_self/cognitive_file_organizer.py`: inventário determinístico,
classificação por evidência, imports Python estáticos, hashes e duplicatas, cache incremental,
propostas conservadoras em dry-run, movimento autorizado com journal e rollback verificado.
Dados privados e árvores geradas são excluídos da leitura de conteúdo.

## Evidência

- `python -m unittest test_cognitive_file_organizer.py -v`: 2 testes aprovados.
- Testes temporários criaram pasta, movimentaram `trace.log`, verificaram SHA-256,
  reverteram a operação, bloquearam colisão e travessia de diretório.
- Inventário real de `A:\BRAINNET\BRAIN`: 1.847 arquivos, 199 grupos de duplicatas,
  10.137 ms, zero chamadas LLM; categorias: 505 gerados, 492 testes, 400 códigos Python,
  176 desconhecidos, 126 configurações/dados, 66 relatórios, 46 privados/persistentes,
  36 documentos. Plano dry-run: 56 artefatos transitórios na raiz de BRAIN.
- Inventário integral de `A:\BRAINNET`: interrompido após mais de 90 s por custo de
  varredura em árvores extensas. Não há contagem integral confiável para a raiz.

## Limites

O grafo cobre imports estáticos; dependências dinâmicas e referências em scripts,
configurações e JavaScript ainda não são comprovadas. O plano não autoriza mover código,
memória, modelos nem relatórios. Nenhuma movimentação ocorreu na árvore real.
O journal registra etapas, mas recuperação automática após interrupção ainda requer
validação adicional. Não integrar ao Kernel nem aplicar propostas reais nesta versão.
