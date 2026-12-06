# BRAINNET — coordenação R01

Estado: OPEN. Base comum imutável: `8ad04257c322e3694f958f66afafa64598f7371a` (review/moac-integracao-cotidiana). Branches: round/R01/chat-1, round/R01/chat-2, round/R01/chat-3, criadas a partir dessa base. Consultar este arquivo na branch round/R01/chat-1; durante R01 ainda não está na operacional.

- Chat 1: Kernel, supervisor, ciclo cognitivo, recursos e coordenação; inventário e diagnóstico operacional, ativação seletiva segura. Log docs/coordination/R01/CHAT1.md.
- Chat 2: memória e MOAC textual; validar/integrar memória existente, sem editar Kernel; fornecer pontos de ligação. Log docs/coordination/R01/CHAT2.md na própria branch.
- Chat 3: percepção, audiovisual, navegador, editor e GUI; integrar sensores existentes, sem editar Kernel; fornecer pontos de ligação. Log docs/coordination/R01/CHAT3.md na própria branch.

Cada entrega fixa seu HEAD, registra testes reais/simulados/não executados, limitações e solicitações de integração. Não sobrescrever arquivos de outro chat. Não editar a operacional nem iniciar R02 antes do corte conjunto. Chat 1 verifica os três HEADs, aplica ligações necessárias, integra e publica por fast-forward; isola regressões críticas, preserva dados locais, não faz force push/main. Confirmar aplicação Windows somente mediante recibo. Nenhum chat deve aguardar indefinidamente: ao terminar seu incremento, registrar READY/PARTIAL/BLOCKED. Sem novas ampliações de escopo durante o fechamento.
