# P58.6 — experimentos isolados e timeout

## Timeout reproduzido

Os 13 arquivos selecionados foram executados individualmente em subprocessos
com limite de 15 s. Doze concluíram com PASS. O único timeout foi
`BRAIN/test_hybrid_perception.py`; com `-vv`, o último teste iniciado foi
`test_ocr_success_never_calls_vlm`, após a coleta de 24 itens. O bloqueio ocorre
durante a execução do primeiro teste, não na coleta. Nenhum teste foi desativado.

## Worktree e primeiro lote

Foi criada a worktree experimental `A:\BRAINNET_P58_6_WORKTREE_20261201`.
O rename de `BRAIN/test_p54_archive_research.py` para
`tests/p54/test_p54_archive_research.py` falhou na validação: o teste depende
do `BRAIN` como diretório de importação (`workspace_chat_archive` não foi
encontrado). O lote não foi incorporado à branch principal; a falha confirma
que um shim de compatibilidade ou ajuste de `PYTHONPATH` seria necessário.

## Dependências e ciclo

O scan anterior confirmou carregamento dinâmico por `importlib`, subprocessos,
`DynamicSkillLoader` e registros de ações. O ciclo causal continua restrito aos
contratos de `causal_trajectory` e `concept_cortex`; não foi alterado no
experimento porque a extração exigiria uma interface transversal.

## Estado

Nenhum arquivo operacional, banco, modelo ou atuador foi alterado. A worktree
experimental deve ser removida somente por procedimento separado e autorizado.
