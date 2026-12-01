# P58.2 — consolidação e organização segura

## Preservação

- Branch: `codex/p58-organizacao-cognitiva`.
- HEAD antes desta documentação: `d06a876`; commits `2040956` e `d06a876` existem.
- Bundles P58.1 passaram `git bundle verify` e preservam as referências listadas.
- Restauração de ensaio concluída em `D:\BRAINNET_BACKUPS\P58_2_20261201_2005\restore_root` e `restore_inner`; `git fsck` não reportou erro.
- Cópia reversível da árvore interna, incluindo não rastreados e worktrees, criada em `D:\BRAINNET_BACKUPS\P58_2_20261201_2005\archive\BRAINNET_internal`.

## Consolidação seletiva

Os 36 caminhos divergentes continuam sem merge automático. A UIA `c51e8d1` foi
considerada candidata a integração seletiva, mas exige comparação de contratos
em `BRAINNET.py`, `uia_chat_readonly.py`, `perception_eye.py` e
`command_catalog.py`; nenhum módulo foi substituído nesta etapa.

## Organização

Foi criado `docs/reports/README.md` como índice por categoria. Relatórios
históricos não foram movidos: há referências cruzadas e a movimentação em massa
seria de alto risco. Nenhum Python, banco, modelo ou configuração operacional
foi reorganizado.

## Resultado

Nenhuma exclusão ou arquivamento destrutivo ocorreu. A cópia no D: é um arquivo
reversível; a origem permanece intacta. A próxima ação segura é revisar os
contratos UIA e, separadamente, aprovar eventual arquivamento físico.
