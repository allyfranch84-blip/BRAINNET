# P54.6C.1 — correção de regressão do arquivo

Base: 7be0b18106be0ef2e40057aa6e2d015d8366d837.

O teste histórico test_workspace_p51.py::test_recall_from_distinct_conversations falhou porque save descartava qualquer conversa nova sem mensagem de usuário, incluindo registros válidos produzidos somente pela BRAINNET. A condição foi restringida a listas vazias e à única mensagem sintética "BRAINNET pronta." utilizada pelo shell. Conversas existentes, relatórios e registros somente de assistente permanecem válidos. Preservadas a idempotência, pastas, ramificação e remoção lógica.

Teste histórico mantido sem alterações. Dois casos de regressão adicionados. Revisão estática; testes locais pendentes. Nenhuma operação sobre o banco real; nenhuma mudança de interface, pesquisa ou atuador.
