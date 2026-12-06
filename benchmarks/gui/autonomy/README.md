# GUI-002 — protótipo de autonomia delegada

Roadmap aprovado pelo usuário em 06/12/2026. Base P63 53fb24c77627ac74fcbf18734317fa741b991ef5. Direção Living Organism: superfícies arredondadas e translúcidas, tipografia e tema existentes, controles intuitivos; densidade técnica reservada à telemetria. Home e GUI-001 congelada não alteradas.

## Escopo
Componente React experimental não montado no produto, styles locais, projeção pura e testes. Não chama bridge, não cria tokens ou autoridade, não persiste rascunhos, não executa efeitos. Seleção de modo é rascunho; valores de snapshot/recibo são fixtures. Controles de aplicação, pausa e revogação permanecem desabilitados. Não demonstra A01–A09 nem funcionamento real. Nenhuma preferência de runtime modificada.

## Contrato proposto, não aprovado
P63/Events devem confirmar esquema e transporte confiável: snapshot versionado, revision monotônica por sessão, estado confirmado, modo, limites de tarefas/canais/contas/destinatários/operações/dados/recursos, validade e origem. Recibo correlacionado por requestId/kind/requestRevision, estado e nova revisão. Projeção não é validação de segurança: Kernel deve validar autorização, relógio, sessão, escopo, frescor, origem, revogação e efeito; eventos externos nunca concedem autoridade. Protótipo não confirma pausa/revogação até recibo e snapshot coerentes; enquanto contrato de pausa específico não existe, exige modo não delegado confirmado. Expiração de apresentação não substitui revogação no Kernel. Nenhum dado de autoridade em localStorage ou H-MEM. Não expor escopo privado no indicador de chat.

## Verificação
27 casos sintéticos da projeção executados no runtime JavaScript isolado durante autoria, todos aprovados. Arquivo node:test reproduz os mesmos casos; runner Node, React/Vite, render Windows e A01–A09 reais ainda não executados nesta rodada. Comando de reprodução: node --test benchmarks/gui/autonomy/autonomyPresentation.test.mjs.
Próximo: acordar contrato P63, testar com adaptador isolado e sessão/revisões reais; integração somente após decisão do integrador, regressão e autorização de release. Separado de CUT-P63-01.
