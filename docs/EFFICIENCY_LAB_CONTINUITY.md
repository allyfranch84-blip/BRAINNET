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
