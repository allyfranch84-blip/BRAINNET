# Continuidade de conversa e contexto por ambiente — R01

Base: 61c96ddad294422651cdf75fa0b98c5274db6182. Branch operacional: review/moac-integracao-cotidiana.

- Arquivo SQLite existente: salvar mensagem humana antes da inferência e resposta normal antes de liberar o envio; permitir checkpoint durante processamento. Erros explícitos e tentativa de salvar novamente. Nenhuma segunda base.
- Editor: arquivar perguntas e análises/propostas no chat ativo, com caminho, SHA e linhas; recuperação limitada por conversa e revisão do arquivo. Propostas continuam inertes, sem aplicação automática. Editor vazio tem chat técnico; revisão/edição com arquivo usa ponte existente.
- Notas: transmitir identidade da nota salva efetivamente aberta por turno; não lê rascunho não salvo, nem transforma conteúdo em instrução. Comandos explícitos preservados. Navegador: preservar contrato existente tab_id/local_start, sem inventar leitura ou autorização.
- Verificação: teste novo BRAIN/test_workspace_surface_continuity.py; executar em ambiente local e repetir fechamento/reabertura real do pywebview e alternância entre abas. Não há confirmação de funcionamento Windows ou execução do modelo nesta publicação remota.
- Rollback: reverter este commit, sem remover ou limpar o banco local. Não executar instalação/restart nem alterar configurações privadas.
