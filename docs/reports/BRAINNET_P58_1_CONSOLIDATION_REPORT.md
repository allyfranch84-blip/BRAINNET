# P58.1 — consolidação segura das raízes Git

## Resultado da auditoria

As oito localizações foram verificadas. No início da auditoria, `A:\BRAINNET` era
a raiz oficial na branch `codex/p58-organizacao-cognitiva`, HEAD `2040956`; o
relatório foi então registrado no commit local `cfdc019`. `A:\BRAINNET\BRAINNET`
está em `review/p1-uia-chat-readonly`, HEAD `c51e8d1`, com referência remota
`origin/review/p1-uia-chat-readonly` em `8fc5510` e alterações locais.

Os caminhos `A:\BRAINNET_worktrees\intent-cardinality` e
`A:\BRAINNET_P45_REVIEW` foram informados sem a localização real; o primeiro
worktree está em `A:\BRAINNET\_worktrees\intent-cardinality` e o segundo existe
como worktree registrado, mas não foi reconhecido por `git -C` durante a leitura.
`A:\BRAINNET_GITHUB_TEST` também está registrado no Git interno, mas sua árvore
não pôde ser tratada como checkout utilizável.

| checkout | branch/HEAD | tamanho | estado |
|---|---|---:|---|
| raiz oficial | `codex/p58-organizacao-cognitiva` / `2040956` | 14.541.440.697 bytes | 3 não rastreados |
| cópia interna | `review/p1-uia-chat-readonly` / `c51e8d1` | 310.876.843 bytes | AGENTS modificado, ensaio, worktrees e docs não rastreados |
| intent-cardinality | `fix/intent-cardinality` / `52a77e9` | registrado | limpo |
| brainnet-capabilities | `codex/brainnet-capabilities` / `8348b73` | 136.334.612 bytes | limpo |
| intent-cardinality-70 | `fix/intent-cardinality-70` / `5ff0fa0` | 8.243.032 bytes | ahead 1, behind 7 |
| p51 communication | `codex/p51-communication-bridge` / `2de8ae6` | 7.571.941 bytes | modificações e dados não rastreados |
| P45 | `review/p45-motor-segments` / `7119d7a` | worktree registrado | checkout não acessível por `git -C` |
| GitHub test | `dev/p44-integration` / `52a77e9` | worktree registrado | checkout não acessível por `git -C` |

O repositório interno tem 463 caminhos rastreados. A comparação com a raiz
oficial encontrou 462 caminhos comuns: 426 hashes iguais e 36 divergentes.
Não foram encontrados junctions ou links simbólicos na árvore auditada.

## Commits e funcionalidades

`c51e8d1` acrescenta a proteção de identidade UIA, exige HWND/PID explícitos,
limita nomes de controles e mantém o resultado como leitura não autorizadora.
Essas alterações são relevantes, mas não devem ser mescladas cegamente: há
divergências em `BRAINNET.py`, `perception_eye.py`, `uia_chat_readonly.py`,
`command_catalog.py` e na GUI.

`codex/brainnet-capabilities` contém 76 caminhos diferentes da `main`; as
branches de intenção têm entre 36 e 61 caminhos diferentes. A presença de
arquivos semelhantes na raiz não comprova que seus contratos e testes estejam
integrados. A consolidação deve selecionar commits e executar testes por módulo.

## Backup verificável

Foram criados e verificados bundles completos no HDD:
`D:\BRAINNET_BACKUPS\P58_1_20261201_195240\root.bundle` e
`inner.bundle`, com `show-ref` e listas de worktrees. Os hashes SHA-256 estão
registrados na saída da operação e os bundles passaram `git bundle verify`.

## Plano de arquivamento

1. Confirmar aprovação para arquivar.
2. Copiar a cópia interna e worktrees para uma pasta versionada no D:, sem
   sobrescrever backups existentes.
3. Verificar SHA-256, bundles, referências e restauração em diretório separado.
4. Só depois de uma restauração aprovada, remover a cópia original por operação
   supervisionada. Nenhuma etapa de movimentação foi executada nesta missão.
