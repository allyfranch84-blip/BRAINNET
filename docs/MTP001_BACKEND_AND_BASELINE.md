# MTP-001 — preparação de benchmark e auditoria de backend
Estado: preparação, sem implementação de preditor. Base 53fb24c77627ac74fcbf18734317fa741b991ef5. Gate de consenso do Chat 4 permanece. Não altera CUT-P63-01.

## Auditoria estática
- BRAIN/inference_backend.py blob 743ff279e504e4d93a733672096df4f61bf5a727, L45–67: InferenceRequest aceita texto/mensagens, limites, schema e cancelamento; InferenceResult texto e contagens opcionais. Não expõe tokenizer, IDs de tokens, logits, draft ou rollback de KV.
- L209–244: HTTPInferenceBackend usa /api/generate e /api/chat (Ollama), /completion e /v1/chat/completions (llama.cpp); schema JSON explícito apenas no adaptador Ollama. Não há contrato de verificação externa de candidatos. Streaming de texto não implica suporte a decodificação especulativa.
- L298–343: stream_events distingue THINKING, CONTENT e evento terminal OPERATIONAL; contagem terminal Ollama de saída apenas. Durações do Ollama, aceitação/rejeição de tokens e TTFT ainda não expostos nesse contrato. Não inventar métricas quando ausentes.
- BRAIN/moac_vehicle.py blob 0a65cc7e7782a69a02b2e20404f7ed1929b0e4b4 L183–253: realize realiza plano com construções e spans; verify_realization refaz realização e confere cobertura/span, não confirma fatos. MTP semântico pode propor plano, nunca contornar validação de evidência. Não alterar essas funções nesta etapa.
- BRAIN/moac_focus.py blob b9e64c2f5ba6b064ff2c5a40585113e6cbe5d227: recall_candidates, graph_candidates e public_construction_candidates existem; escopo e forget_scope precisam ser respeitados. Contrato exato de leitura/aprendizagem depende do Chat 4.
- BRAIN/model_residency_manager.py: admissão existente; não criar escalonador concorrente. Proponente CPU/RAM, índices derivados limitados, verificador GPU somente após prova de capacidade.

## Referência observada (informada pelo usuário, não reproduzida)
Qwen2.5-Coder:3b, 100% GPU, 2,2 GB no ollama ps, contexto 4096, geração 563 tokens / 27,62911 s = 20,38 tokens/s; total 28,1166753 s; load 9,1172 ms; prompt 966 tokens (917 cached), eval 464,207 ms. Não tratar como média, benchmark frio, TTFT ou prova de MTP.

## Protocolo de medição, execução futura em janela exclusiva aprovada
1. Registrar versão/binário Ollama, backend, SHA/digest modelo, tokenizer quando disponível, opções efetivas, contexto, temperatura/seed, threads, GPU/offload, /api/ps, RAM e VRAM. Não alterar serviço em execução.
2. Baseline A: Coder 3B autoregressivo sem memória. B: n-gramas; C: candidatos HDC; D: híbrido. B–D apenas se backend realmente suportar verificação especulativa correta e após consenso. E: MOAC semântico separado, comparado por trabalho útil/tempo e qualidade, não confundido com tokens neurais por segundo.
3. Casos de programação inéditos separados de aquisição: implementação, correção, refatoração, transferência de estrutura e casos negativos (mudança de escopo, polissemia, contradição). Corpus e casos reservados por QA; não ensinar respostas do holdout. Mesmo modelo, prompts, contexto e parâmetros; repetir 5 vezes por condição, alternar ordem para reduzir viés; aquecimento separado do cenário frio. Sem reset/evicção sem lease.
4. Registrar TTFT pela primeira emissão textual efetiva; tempos load/prompt/eval/total da API quando presentes, tokens confirmados, aceitação por rodada, custo de busca/verificação, RAM working set/commit, VRAM, I/O, falhas, qualidade por testes. Mediana/p95 descritivo (mais repetições para estimar cauda robustamente). Cache e contexto explicitados. Não contar tokens propostos/rejeitados como saída nem palavras procedurais como tokens de inferência.
5. Para greedy determinístico, exigir equivalência de tokens e resultados ao baseline quando alegada. Para amostragem, usar algoritmo correto do backend; sem aceitação pela similaridade FHRR. Sem evidência de suporte, registrar UNSUPPORTED, manter autoregressivo. Se custo exceder ganho ou qualidade cair, abster-se/usar fallback. Confirmar que cache não promove hipóteses a fatos, não vaza escopos e respeita revogação.
6. Limite inicial ilustrativo: 20,38 tokens/s é referência, não meta garantida. Exemplo 3 tokens confirmados por rodada ao custo 1,5x = 40,76 tokens/s teóricos, sem contar outros custos. Nenhum ganho medido nesta etapa.

## Pendências antes de código MTP
Chat 4: revisão explícita d10940058f0769a1e72cb8b101051a1295456d9f; API read-only, estado epistemológico, invalidação e política de aprendizagem.
Rust/Events: avaliar custo de recuperação, latência de fila, cancelamento e verificação nativa; não assumir suporte Vulkan/llama.cpp a proponente externo.
QA/Analista: revisar holdout e métricas. Manter ramo isolado e P0 independente.
Não há teste novo executado, backend local acessado, alteração de memória, kernel ou configuração, nem implementação de preditor.
