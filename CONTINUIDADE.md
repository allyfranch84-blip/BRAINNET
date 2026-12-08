# CONTINUIDADE — BRAINNET
**Entrada única para a frente semântica/neuro-hiperdimensional.** Leia este arquivo no início de uma nova conversa, confirme HEADs e diffs reais; não presuma que a instalação local já foi atualizada. Este índice não substitui as diretrizes nem é prova de execução. Atualizar ao encerrar cada rodada, com evidência e pendências; manter histórico técnico nos checkpoints e Git, não transcrições integrais. Não inserir segredos, conversas privadas ou bancos pessoais.

## Estado e autoridade
- Repositório: https://github.com/allyfranch84-blip/BRAINNET
- Raiz operacional: A:\BRAINNET; a pasta aninhada BRAINNET não é a operação.
- Operacional: review/moac-integracao-cotidiana, SHA confirmado f73a50d6de2681f140c5d2188d871f8b9d240e3f (seção 18 da diretriz, mudança documental).
- Revisão cumulativa: review/moac-semantic-expansion-s01. Último código HN05a: 41f33c8e81b817efc8d0d98e53f60f7e8ffe5fc0. Consultar HEAD para o commit documental posterior; não criar branches paralelas para a mesma frente.
- Ler integralmente [diretriz central.md](diretriz%20central.md), [AGENTS.md](AGENTS.md), [leia antes.md](leia%20antes.md), [WAVES.md](WAVES.md) antes de mudanças; consultar checkpoints conforme escopo. Diretriz §18: aprendizagem contínua, especialistas próprios, independência do corpo, integração H-MEM/MCOA/FHRR/WAVES, aprovação e validação antes de assimilação.
- Preferência: local, CPU/RX580 8GB, sem API externa paga, versão única, nenhuma memória ou coordenador paralelo. Não confundir autorização de desenvolvimento com instalação, treinamento sobre dados privados, restart ou atuação física.

## Evidências e checkpoints
| Frente | Estado | Evidência / próxima lacuna |
|---|---|---|
| K05c.0 | código integrado, detector opt-in | [checkpoint](docs/KERNEL_K05C0_CHECKPOINT.md); ONNX real compatível, hash e imagens anotadas pendentes |
| S01 | CI aprovada, revisão | [ordem](docs/CODEX_S01_SEMANTIC_VEHICLE.md); comparação híbrida 1000→4000 e qualidade não medidas |
| S02 | CI aprovada, revisão | [checkpoint](docs/KERNEL_S02_OFFLINE_RETRIEVAL.md); encoder CPU real e corpus português pendentes |
| HN01/HN02 | CI aprovada, revisão | [checkpoint](docs/HN01_HN02_CHECKPOINT.md); projeção estática e protótipos incrementais, teste com embeddings reais pendente |
| HN03 | CI aprovada, revisão | [checkpoint](docs/HN03_LEARNED_PROJECTION.md); parâmetros de camada diagonal aprendidos; corpus real pendente |
| HN04 | CI aprovada, revisão | [checkpoint](docs/HN04_WAVES_TEMPORAL.md); [run 47963438947](https://github.com/allyfranch84-blip/BRAINNET/actions/runs/47963438947) Windows/Linux/GUI success; evolução fase em diagnóstico explícito, não resultado de produção |
| HN05a | CI do código aprovada, revisão | [checkpoint](docs/HN05A_FREQUENCY_CALIBRATION.md); calibração escalar supervisionada, não rede oscilatória treinada nem acoplamento; [run 47964018090](https://github.com/allyfranch84-blip/BRAINNET/actions/runs/47964018090) success |
| S03/HN05b/HN06–09 | pendentes | realização neural, frequência por dimensão ou acoplamento se ganho demonstrado, consolidação REM, integração e transferência |

Relato Codex mais recente disponível: Windows Python 3.12, 18 testes focais S01/K05c.0 em 3,10 s, sem falhas/skips, checkout temporário SHA 39bd5c16ba927758ae8b1a541e94f5d06efef457. OpenCV 5.0.0 disponibiliza cv2.dnn. Nenhum listener 11434/11435; Ollama instalado, não iniciado. Operacional local então em 7fb2877; atualização para f73a50d não confirmada no PC. CI hospedada não substitui execução local. Não houve medição semântica/visual real, pesos e corpus pendentes.

## Próxima ação prioritária (evitar experimentos infinitos)
1. Codex em checkout isolado da revisão, confirmar SHA e executar regressão focal S01/S02/K05c.0/HN01–05a (comando no checkpoint HN05a). Não reiniciar serviço nem modificar operação.
2. Validar encoder CPU real, corpus público rotulado e splits reservados; S02/HN01–03. Usar E5 Small local verificado, MiniLM comparativo. HN04/05a: episódios temporais com timestamps de aquisição conhecidos; comparar controle estático, recência, fase e controles embaralhados; treino/validação/teste por grupo de origem. Reportar custo, erros e resultados negativos.
3. Retomar YOLOX com pesos compatíveis e hash; S01 com instância Ollama autorizada e tokenizer fixado. Nenhuma promessa de 4×.
4. Antes de HN05b/HN06/HN07 e promoção, obter evidência real útil, escolher baseline mais barato, planejar consumidor existente, preservar autoridade e rollback. Não acumular mecanismos sem benefício demonstrado. S03 deve medir custo total de geração, coesão e factualidade, não só tamanho.
5. Atualizar CONTINUIDADE.md e checkpoint técnico com evidências, estado do HEAD, o que não foi executado e ordem seguinte. Se outra frente tocar os mesmos arquivos, reconciliar sem força ou sobrescrita.

## Retomada por outro chat
“Leia o CONTINUIDADE.md da branch review/moac-semantic-expansion-s01, confirme os SHAs e leia as diretrizes/checkpoints citados; continue pelo próximo bloqueio verificável, preservando uma versão operacional.”
