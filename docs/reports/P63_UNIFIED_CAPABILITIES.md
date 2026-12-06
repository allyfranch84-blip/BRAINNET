# P63-UNIFIED — matriz de integração e aceite
Chat 1 / integration — GOV-002-A. Fotografia estática do candidato e9de6dc15be5a290f9dfa093ce5a58d3e90f15f7, reunindo P63 aaa08b7 e VibeOS 084b887 via PR #8. Não é release. Coordenação e decisões permanecem no repositório privado BRAINNET-CONTROL.

## Perfil e consumidores
| Componente | Perfil supervisionado mínimo no candidato | Consumidor / evidência de código | Pendência |
|---|---|---|---|
| PerceptualPresent | Habilitado por padrão, opt-out preservado | experimental_lifecycle.start; BrainnetKernel.run; deliberation_context e _translate_desktop_goal | Frescor, custo e funcionamento Windows |
| CognitiveContext | Instanciado na bridge; contexto compartilhado derivado | browser_task_plan.propose e tradução desktop; não determina autorização | Consumidores legados ainda não unificados |
| ConceptualIndex | Sob demanda, leitura indexada de relações | _moac_durable_public, MOAC e planejamento de lição revisada | Isolamento e ausência de criação/escrita em consultas, cobertura de sentidos |
| Relações ensinadas | Condicionais à lição local revisada e perfil supervisionado; seleção explícita de laboratório apenas para chat | recall_lesson, reviewed_planning_relations | Existência do banco local, proveniência, generalização; não é aprendizagem autônoma |
| GoalFrame / fila web | Rota tipada e limitada | browser_task_plan.goal_frames/propose/resume | EVT-002; efeitos entre aplicativos não unificados, despacho não prova entrega |
| P-DAG / REM | Não inicializados no construtor mínimo | Perfil completo inicializa P-DAG e REM; manutenção REM explicitamente desabilitada | Integração seletiva com precondições e recibos, sem consolidação destrutiva |
| H-MEM legado | Sob demanda em rota Kiwix; não inicializado no construtor mínimo | _get_kiwix_hmem | Identidade, isolamento e preservação de evidência |
| AdaptiveObserver / VibeOS | Sinal de atividade integrado; launcher fixa BRAINNET_ADAPTIVE_OBSERVE=0 no mínimo | _push_event chama notify_activity se observador existe; run pode iniciar por flag | Não ativado por padrão; medir carga/cancelamento antes de mudar política |
| GlobalProprioception | Observador contínuo desativado pelo launcher, consulta sob demanda existente | _get_global_proprioception, tradução desktop | Medir disponibilidade e topologia, distinguir cache de observação |
| FHRR/QFHRR, polissemia e álgebra | FHRR inicializado; sem prova de semântica generalista pela álgebra | Índices/contexto e componentes experimentais | Recuperação por relações, comparação com baselines e holdouts |
| Motor | Effector/ActuatorBridge existentes, trabalhador único no mínimo | Rotas tipadas e verificadores atuais | Coordenação de superfícies, falha sem repetição, prova de objetivo |

## Aceite comum por fatia
1. Pedido normal, paráfrase e contraste de sentido; objetivo explícito, contexto fresco, hipóteses e limites, não comando lexical.
2. Planejamento tipado com capacidades/precondições, alternativa segura quando incapaz; evidência e autorização independentes.
3. Execução simulada e negativa (alvo mudou, cancelamento, sem autorização, despacho sem efeito). Não repetir efeito incerto.
4. Aprendizagem com origem, identidade e preservação de fontes; retenção após reabertura e transferência para caso inédito, não resposta memorizada.
5. Qualidade e custo integral por baseline, chamadas neurais, p50/p95 e memória. Distinguir medições reais de sintéticas; registrar indisponibilidade.
6. Revisão por contrato e por SHA; regressão combinada no candidato, avaliação independente e teste final do usuário sobre versão congelada. Somente integrador promove após autorização, nenhum teste físico simultâneo.

## Validação desta montagem
GitHub confirmou merge sem conflito textual. Inspeção estática do candidato confirmou wakeup VibeOS, shared_context em web/desktop, consulta read-only e configuração da percepção. Nenhuma execução Windows ou pytest integrado nesta rodada; não há workflow push reportado para e9de6dc. Resultados anteriores 32/33 e 4/4 são históricos, não resultado do candidato. A possível gravação prévia em H-MEM ainda não foi inspecionada. O branch operacional e main não foram alterados; nenhum reinício. A matriz não prova disponibilidade em runtime.
