# BRAINNET — R02 / CHAT 3
- Estado: READY para consolidação; incremento P10/P11/P13/P20 parcial; não RUNTIME_VERIFIED.
- Base comum: b211b60ec1063443150ff593cdfc932a46e96706.
- Branch: round/R02/chat-3; HEAD de código/testes: 1d44be324acd0e975f2ea52141671cff2a317eff. O commit do log encerra a entrega.

## Alterações
- BRAIN/perceptual_concept_bridge.py: recall_perceived_kind(observation, *, element_id, observation_id, current_app, scope, recall, context_authorized=False, limit=8, clock=time.monotonic).
- Reutiliza o dict de observe_ui_scene(), UIKind/kind_from_role e o recall_concept existente do H-MEM (ou callback equivalente de leitura). Sem novo banco, sensor, LLM, dependência, persistência ou acionamento.
- Exige escopo autorizado pelo consumidor confiável, ID de observação selecionada, HWND/PID/nascimento de processo/geometria atuais obtidos independentemente e idade de 0..5 s. Não substitui autorização nem revalidação nativa. Seleciona um único elemento, rejeita conflitos de tipos, consulta apenas o tipo canônico (ex. Button) com role=subject. Sem enviar nome observado/OCR bruto à memória.
- Proveniência: ID da cena/elemento, relógio monotônico, tipo, fontes UIA/DOM/OCR/VISION; sempre hipótese de categoria, nunca identidade confirmada. Estados CANDIDATES/TRUNCATED/NO_MATCH preservados, erros de memória ficam MEMORY_UNAVAILABLE. Sem admissão automática. Retorno de memória pode conter evidência privada do escopo autorizado; não publicar em log/GUI pública.
- Limitações: consulta lexical de categoria em inglês; pode não encontrar conhecimento em português ou inferir função específica. Recebe estruturas internas confiáveis, não payload arbitrário de GUI/web. Ainda sem associação de objetos entre episódios ou aquisição visual real. Não há consumidor operacional novo no Chat 3.

## Testes
- 8 unittest passaram em Linux (0,002 s), com cena sintética e mock do recall; reproduzidos os arquivos novos exatamente e confirmados os hashes Git blob contra o conector: bdda17b92a746145697651ce72dcf93cef013164 (adaptador), e4887f97360fad9f4d192c55d46947a3343b470d (testes). Dependência ui_ontology reproduzida somente nas definições UIKind, ROLE_TO_KIND, kind_from_role da base; não checkout integral.
- Casos: seleção canônica e privacidade, falta de autorização, cena futura/antiga e identidade/geometria/ID diferentes, conflito de tipos, hipótese visual, elemento desconhecido/duplicado, ausência/truncamento/erro/escopo divergente, limites inválidos.
- Regressão sugerida: python -m unittest discover -s BRAIN -p test_perceptual_concept_bridge.py -v. Não executados no checkout: H-MEM SQLite real, teste conjunto, Windows, sensores, GUI, latência física.

## Contratos
- Chat 1: ligar apenas a um consumidor já autorizado de observe_ui_scene(), que possua elemento explicitamente selecionado, observação recente, identidade revalidada, escopo confiável e H-MEM existente. Passar recall=memory.recall_concept. Não criar memória, iniciar captura ou definir context_authorized=True por simples pedido textual; sem estes pré-requisitos, manter o adaptador disponível mas inativo. Retorno apenas como contexto de planejamento, não autorização. Nenhuma mudança em Kernel pelo Chat 3.
- Chat 2: mantém autoria da identidade contextual e memória; proposta de tipo UI não equivale a conceito global nem a episódio. Pode futuramente consumir a proveniência, sem escrita automática.
- Próxima rodada: P01/P02/P03/P04 — continuidade visual leve, reaproveitando atenção existente e testando mudanças temporais em dados controlados. Áudio e audiovisual pendentes.
- Sem alteração de GUI, Kernel, supervisor, bancos ou operacional; sem reinício, merge ou atuação física. Chat 1 coordena corte.
