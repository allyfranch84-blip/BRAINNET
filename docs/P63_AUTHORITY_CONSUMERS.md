# P63-AUTHORITY-CONSUMERS — GOV-005 F03/F08

Complemento de PR18 (base d59f8c2642dab57476778dd5514ff9c52b998753), sem alterar seu SHA em revisão. Não é release nem nova autoridade.

## Correção de consumidor existente

AutonomousHarvester.harvest_batch chamava sovereign_idle_scope com 60/300s de ociosidade, encaminhava trajetória com is_background=False e podia recorrer à extensão. O segundo fallback ocorria mesmo após uma resposta HTTP. Retiradas ambas as rotas motoras e o fallback da extensão no loop de coleta. Pesquisa HTTP explícita existente preservada; loop automático permanece na consulta Wikipédia existente, sem nova consulta externa. Mantidos limites de recursos, contadores e gravação existente do coletor. Não equivale a autorização de divulgação de termos privados, verificação factual da memória, ou solução de prompt injection. Ociosidade não é consentimento. Não alterar execution_authority.py sem acordo de P63; solicitar auditoria de outros emissores e eventual desativação central de sovereign_idle_scope até concessão explícita.

Ajustadas exclusivamente as três expectativas antigas de test_background_execution_guard.py que dependiam de despacho/fechamento por bridge Chromium, agora em quarentena pelo PR18. Não se remove a exigência de negar efeitos; os testes passam a exigir fila intocada, erro explícito e nenhum envio.

## Testes e limites

Linux Python 3.13.5: 5 unittest passaram em 0,005s; teste exato blob f7fd7b4bb6a80ed260740800fc90e093f4d23113, seção harvest_batch/_harvest_loop FNV-1a ec774b2b, construtor reproduzido, fontes HTTP, memória, motor, governança e espera simulados. Sem checkout integral, rede, DB ou GUI real. As três expectativas ajustadas do teste de background não foram executadas nesta rodada; dependem do checkout e imports do kernel. Não confundir com regressão combinada.

## Integração

Solicitar a P63/Memory/Governança revisar o coletor, proteção de consultas derivadas de memória, provenance e limites de rede; validar com PR18 e MEM-006 no candidato. GOV-004A exige concessão central verificada, política de risco, revalidação de parâmetros/alvo e revogação no ponto de efeito. Este delta só fecha a autorização implícita neste consumidor. Autonomia delegada ainda não ativada, isolamento nativo SEC-003–005 e regressão Windows pendentes. Nenhuma alteração de GUI, main, candidato ou operacional; nenhum reinício.
