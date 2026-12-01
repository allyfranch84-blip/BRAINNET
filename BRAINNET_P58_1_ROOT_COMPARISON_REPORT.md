# P58.1 — comparação das raízes Git

## Estado verificado

| Item | Raiz oficial | Cópia interna |
|---|---|---|
| Caminho | `A:\BRAINNET` | `A:\BRAINNET\BRAINNET` |
| Branch | `codex/p58-organizacao-cognitiva` | `review/p1-uia-chat-readonly` |
| HEAD | `c02b878` | `c51e8d1` |
| Arquivos rastreados | 668 | 463 |
| Espaço em disco | 14.541.429.023 bytes | 310.876.843 bytes |
| Estado | 3 arquivos locais não rastreados | alterações locais, `_ensaio`, `_worktrees` e `docs` não rastreados |

Os repositórios são independentes. Não há ancestralidade Git comum utilizável
para um merge direto. Entre arquivos rastreados, 462 caminhos são comuns: 426
possuem o mesmo SHA-256 e 36 divergem. A cópia interna possui um caminho
exclusivo (`BRAIN/00001 futuro BRAINNET.md`); a raiz oficial possui 206 caminhos
adicionais. Isso identifica redundância de conteúdo, mas não autoriza apagar a
cópia interna nem seus worktrees.

## Referências antigas

Foram encontradas referências a `A:\BRAINNET\BRAINNET` no AGENTS da cópia
interna, relatórios históricos e alguns documentos. Os launchers da raiz oficial
usam `A:\BRAINNET\BRAIN`, a GUI externa e as portas 5173/5198. O launcher interno
continua apontando para os mesmos caminhos operacionais, mas a documentação
interna ainda descreve a cópia aninhada como fonte de verdade.

Não foram encontrados junctions ou links simbólicos na árvore auditada. A raiz
oficial possui worktrees registrados (`_worktrees` e `A:\BRAINNET_P45_REVIEW`);
a cópia interna possui quatro worktrees e uma área de ensaio. Esses diretórios
devem ser preservados no plano de arquivamento.

## Risco e plano reversível

O arquivamento proposto é uma cópia versionada para
`D:\BRAINNET_BACKUPS\P58_1_<timestamp>\BRAINNET`, acompanhada de um bundle Git,
`git show-ref`, lista de worktrees e manifestos SHA-256. A movimentação deve ser
precedida por teste de restauração em diretório separado e aprovação específica.
Até essa aprovação, nenhum arquivo da cópia interna será movido ou removido.

## Organização de baixo risco

Atualizei apenas o `AGENTS.md` da raiz oficial para declarar `A:\BRAINNET` como
fonte oficial e registrar a cópia interna como histórica pendente de arquivo.
Nenhum código, banco, modelo, perfil, configuração privada ou launcher foi
alterado.
