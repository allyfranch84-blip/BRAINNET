# P58.3 — organização física e consolidação seletiva

## Organização documental

Foram reorganizados fisicamente 31 arquivos rastreados com `git mv`; dois
novos registros P58 foram adicionados:

- `docs/architecture`: 1 documento;
- `docs/decisions`: 4 documentos JSON/decisões;
- `docs/deployment`: 1 relatório;
- `docs/guides`: 2 documentos;
- `docs/reports`: 24 relatórios (23 históricos e o relatório P58.3);
- `docs/validation`: 1 relatório.

`AGENTS.md` permaneceu na raiz. Não houve alteração de conteúdo nos arquivos
movidos; os renames foram detectados como 100% pelo Git. Foram encontradas duas
referências históricas a nomes antigos em documentos movidos; elas não afetam
execução, mas devem ser atualizadas numa revisão documental posterior.

## UIA (`c51e8d1`)

A implementação atual de `BRAIN/uia_chat_readonly.py` já valida HWND/PID,
processo próprio, janela de nível superior, identidade antes/depois e limita
retorno de controles. `perception_eye.py` mantém a percepção foveal separada e
possui limites de profundidade/quantidade. Os testes UIA cobrem esses contratos;
nenhuma substituição ou cherry-pick foi necessário.

## Verificação

- UIA e comandos: `32 passed, 15 subtests passed`.
- Build da GUI externa: Vite concluiu com sucesso; apenas aviso de chunk >500 kB.
- `git diff --check`: sem erros.
- Atuadores, bancos, modelos e serviços: não acionados.

## Worktrees e riscos

As worktrees sem checkout utilizável continuam apenas registradas. Nenhuma foi
removida. A lista de remoção segura permanece condicionada a uma restauração
independente e autorização específica.
