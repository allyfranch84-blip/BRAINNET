# Efficiency Lab — R00/R01: auditoria inicial e recuperação compacta

Base operacional observada: e36eed6f3239ac1c9ddd96dac69af38748590c76. Canal Dell BRAINNET-CONTROL issue 3 aberto, sem comentários ou recibos na consulta. SHA instalado, GUI, disponibilidade do supervisor e causa de 0xC0000005 não confirmados. Não enviar pedidos sem sessão autorizada; nenhuma credencial solicitada.

## R00/R01 — achados
- BRAINNET.py _budgeted_conversation instancia HTTPInferenceBackend com Ollama diretamente; suporte llama.cpp em inference_backend.py não demonstra uso no chat cotidiano.
- conversation_policy.py seleciona modelos compactos como último recurso na rota automática, mas prose_recovery_model não admitia brainnet-qwen3:0.6b-q8. Consumidor real: _vehicle_chat, recuperação textual delimitada de qwen3:4b-thinking após terminal remoto e orçamento elegível, sem notas/contexto associativo/prévia. O caso do próprio 0.6B não é abrangido por esse consumidor.
- A rota de prosa transmite thinking real e separa CONTENT; ausência de texto final é ReasoningLoop. O alias brainnet-qwen35:4b-q4 tem think=False e guarda específica; não generalizar essa política sem benchmark.
- Limites de prosa automática e deadline precisam de medição ponta a ponta. Não mudar limites ou desativar segurança por hipótese.

## Candidato focal
Apenas acrescentar o alias compacto já utilizado na política de seleção ao fim da lista de recuperação existente. Preservar ordem anterior, filtro de catálogo, exclusão do modelo que falhou, orçamento, condições de retry, permissões e demais rotas. Não implica superioridade neural nem resolve travamento nativo do 0.6B.

Referência anterior reproduzida em recorte Python isolado: catálogo com qwen3:4b-thinking e alias 0.6B retornava None. Recorte da função corrigida e filtro de papéis: 7 casos aprovados no Linux (seleção, ausência, exclusão, papéis incompatíveis, prioridade anterior e UNKNOWN legado). Não checkout integral; DNS de github.com indisponível no ambiente de execução. Novos casos no teste existente, execução integral e CI pendentes. Nenhum modelo/backend/GUI real executado. Documentação obrigatória recuperada, revisão integral ainda não concluída nesta sessão.

## Gate
Manter em branch de revisão. Antes de promoção: completar leitura obrigatória, verificar concorrência e executar python -m pytest -q BRAIN/test_reasoning_recovery.py BRAIN/test_inference_backend.py e regressão pertinente. Confirmar SHA local e supervisor, comparar Qwen3-0.6B Q8_0 puro versus rota direta e híbrida com mesmos pesos e orçamento. R00: localizar inicialização exata e etapa da falha nativa, sem contornar validação de sessão ou privacidade. R02: medir tokens de thinking, texto final, latência, tempo limite e chamadas reais. Sem mudança em bancos, WAVES, GUI, Kernel, credenciais ou supervisor nesta revisão.

## R02 — prazo conversacional e latência de exibição
Base: 3ffe14e674ff1bdbc1d67d96b8eadd75649c3704. A branch operacional ainda estava em e36eed6 na abertura. Prazo global de conversa no perfil mínimo e override textual passa a pelo menos 180/480/900s (FAST/BALANCED/DEEP), preservando overrides maiores e reservas adicionais de planejamento já existentes. A chamada de prosa direta/qualidade/continuação usa o mesmo piso, sempre limitada pelo tempo restante da tarefa; thinking automático específico qwen3:4b-thinking permanece limitado a 2048 tokens/4096 de contexto, mas teto de tempo passa de 210 para 420s. Sem aumento de tokens, contexto, chamadas ou prazos específicos de visão, ferramentas ou recuperação. O prazo global maior não concede autoridade física; a classificação conversacional existente não constitui autorização de ação. Não modifica o timeout original de estágios não textuais.
Streaming: libera imediatamente texto curto que não corresponde ao início do marcador brainnet-viz, preservando sufixos parciais e ocultação do JSON. Não acelera o modelo, apenas reduz atraso artificial de exibição. Testes focais de política e fragmentação adicionados; workflow de integração existente passa a incluir esta branch. CI e validação real pendentes até confirmação externa. Clone local falhou por DNS. Não assumir que testes foram executados pela simples inclusão. O resultado 7/7 indicado em R01 não possui recibo de execução verificável nesta sessão e deve ser tratado como não confirmado.
Supervisor e llama.cpp seguem pendentes. Nenhuma alteração de credenciais, configuração local, WAVES, memória ou Home. Rollback por revert deste commit, sem apagar conversas. Promoção operacional depende de regressão e revisão.

## R03 — indicador leve e saudações neurais
Base 119de37010f0d7b726cb6b76945b97c6906bdb9f. Defeitos relatados: indicador circular completamente parado no modo leve e saudações sempre idênticas. Causas observadas: CSS desabilitava toda animação no modo leve; local_conversation interceptava saudações com literal fixo.
Correções: preservar uma única animação CSS de transformação/opacidade na membrana, sem sombras nem duas camadas rotativas no modo leve, sem alterar Home; estados bloqueados e preferência de acessibilidade reduced-motion permanecem estáticos. Rótulos continuam derivados dos eventos existentes. Não medir movimento como cognição.
Saudações completas (não compostas) no modo auto passam por uma única chamada textual existente, com prompt curto e no máximo quatro entradas recentes limitadas a 250 caracteres, sem inventário operacional, pesquisa, planejamento motor ou assimilação factual. Modo de seleção de modelo existente preservado; quando automático, teto de 1024 tokens e contexto até 4096, sem suprimir thinking nativo. Erro de inferência explícito em vez de saudação fixa. Não garante respostas sempre diferentes; saída depende do modelo. Identidade, sorteio e modos explícitos de comparação preservados. Testes de política/contrato e CSS adicionados, suíte focal inclui projeção de atividade; teste do bridge completo atualizado, execução real Windows/GUI/modelo pendente.

## R04 — chat, rolagem, recibos e critérios visuais
Base 90823150fc7ef2d981e602dea7f043f704d7a10b. Relato real do Dell: primeira expressão GUI ~59065 ms, duração total ~89468 ms, rota LLM_FALLBACK, modelo brainnet-qwen3:0.6b-q8; SHA instalado não confirmado. Não inferir desempenho da R03 a partir desse print.
Correção de GUI: ícones SVG locais acessíveis para copiar/ler/pesquisar/ramificar, somente respostas AI ramificáveis pela GUI, recibos técnicos e painel de pensamento/ações acima da resposta, recolhidos por padrão. Ações rápidas usam texto sem rodapé técnico. A rolagem agora pertence ao contêiner da conversa, segue somente se o usuário está no fim, solta ao subir e permite voltar ao fim. Não altera Home nem cancela streaming.
Rota social: evento explícito e recibo SOCIAL_NEURAL_DIRECT, sem alegar latência melhor nem mudar a escolha automática de modelos sem benchmark. A suite visual de avaliação de detecções e associações entra no CI focal (anotações e recibos sintéticos, não precisão do modelo em hardware). Requer validação real adicional: screenshots anotadas de UI clara/escura, editor, chat, navegador, pequenos alvos, negativos, modais, rolagem, múltiplos monitores; medir precisão/recall, IoU, falsos positivos, latência e RAM, distinguir indisponível de negativo. Não afirmar teste real de VLM nem GUI Windows. Promoção operacional pendente.


## R05 — native thinking across inference stages (review candidate)
- Native local model text is streamed separately from structured proposals in the existing inference path. GUI holds at most eight stages per task and twenty tasks in memory; no archive or knowledge admission. Explicit no-text and truncation; legacy final-answer stream retained for compatibility.
- Removed greeting-specific runtime regex routing; interpret communicative purpose through existing semantic intent and allow one read-only reconsideration of invalid observation. This is not a learned textual grammar or proven accuracy improvement.
- More visible lite orb transform/opacity pulse; OS reduced-motion still respected. No real Dell render or latency measurement yet.
- New unit fixtures exercise exact native fragment forwarding and independent UI stage retention. CI/real hardware results pending. No change to authorization, physical actions or credentials.


## R06 — visual route receipts and CPU shape hypotheses (candidate)
- Live CAPTURE/CPU_GEOMETRY/OCR/OBJECT_DETECTOR/TEXT_ON_OCR/VLM_GROUND/OWN_DOM_SELECTOR receipts. Distinguish textual interpretation from pixel model, correct ground model selection. No new motor permissions or arbitrary clicks.
- Shape candidates in existing captured frame, bounded nested contours; not proof of Paint content or control identity. Native tagged thinking split before final expression. No new photo description route in this increment; VLM image understanding and real hardware evaluation pending.


## Planner sprint 1/4 — preservar intenção entre roteamento e especialista
- Base R06, sem promoção operacional. O consumidor existente recebe a proposta semântica validada; não a substitui por uma nova heurística de conversação. Referências explícitas a controles conservam o caminho situado. Negação, contrato de efeito, identidade e autorização permanecem obrigatórios.
- Testes de encaminhamento único, diagnóstico e negação; validação física ainda pendente. Não significa planejamento geral demonstrado.


## Planner sprint 2/4 — lacunas situadas e escolha de método
- A rota situada agora resolve a lacuna de identidade por rótulo UIA único, seleção neural ou VLM quando não há candidatos; todos exigem reobservação. O rótulo exato também é conferido na inspeção fresca.
- Distingue alvo localizado de adaptador de atuação ausente: não gasta VLM para suprir um executor inexistente. Não implementa clique físico geral. Etapas reais de contexto, UIA, escolha, revalidação, movimento e foco aparecem durante processamento.


## Planner sprint 3/4 — objetivo semântico e memória ativa
- Uma intenção informativa de conceito único pode fornecer o tópico literal ao MOAC/H-MEM, sem depender exclusivamente das formas de pergunta antigas. A solicitação original permanece no fallback. Não amplia pesquisa automática nem grava respostas geradas como fatos.
- Memória de trabalho existente reutiliza o vínculo objetivo–conceito de uma pergunta idêntica, no mesmo chat, somente quando a execução anterior realmente recuperou relações atribuídas. O realizador consulta as relações novamente; nenhuma resposta pronta é armazenada. O vínculo é temporário; a persistência permanece no índice conceitual existente.


## Planner sprint 4/4 — percepção orientada a lacuna e revisão
- Pergunta genérica sobre monitor pode enviar os pixels do mesmo quadro validado ao VLM configurado, se catálogo, prazo e orçamento permitirem. Sem modelo presente, registra o motivo e preserva OCR/geometria. Não instala, não carrega automaticamente modelo maior e não envia a imagem a serviço externo. A consulta explícita /visao continua extrativa. Sem autorização de entrada.
- VLM JSON restrito ao endpoint local sem proxy/redirecionamento; recibos de tokens quando fornecidos. Resultado é hipótese; descarta em mudança de contexto. Falha de adaptador distinguida da falha de percepção.
- Gate focalizado inclui testes de intenção, resolução de lacunas, memória de trabalho e VLM com frames sintéticos; teste real Dell continua obrigatório.
