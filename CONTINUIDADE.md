# CONTINUIDADE — BRAINNET
**Entrada única para a frente semântica/neuro-hiperdimensional.** Leia este arquivo no início de uma nova conversa, confirme HEADs e diffs reais; não presuma que a instalação local já foi atualizada. Este índice não substitui as diretrizes nem é prova de execução. Atualizar ao encerrar cada rodada, com evidência e pendências; manter histórico técnico nos checkpoints e Git, não transcrições integrais. Não inserir segredos, conversas privadas ou bancos pessoais.

## Estado e autoridade
- Repositório: https://github.com/allyfranch84-blip/BRAINNET
- Raiz operacional: A:\BRAINNET; a pasta aninhada BRAINNET não é a operação.
- Operacional: review/moac-integracao-cotidiana, SHA confirmado f73a50d6de2681f140c5d2188d871f8b9d240e3f (seção 18 da diretriz, mudança documental).
- Revisão cumulativa: review/moac-semantic-expansion-s01. Último código HN05a: 41f33c8e81b817efc8d0d98e53f60f7e8ffe5fc0. Consultar HEAD para o commit documental posterior; branches temporárias por responsabilidade conforme protocolo R01 abaixo.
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

## Último relato Codex — evidência local, não execução pelos chats
- Windows, clone isolado SHA 4576588ad0db92bcb10e1e7c7c21794660ef57ac: **55 testes aprovados em 3,12 s, zero falhas/skips**, cobrindo S01, S02, detector, HN01–HN04 e campo existente. HN05a não pertence a esse SHA; sua CI hospedada 47964018090 tem jobs Windows/Linux/GUI success. Não somar contagens históricas. Relato anterior: 18 testes focais em 3,10 s, Python 3.12, OpenCV 5.0.0 cv2.dnn.
- Operação local limpa em f73a50d6de2681f140c5d2188d871f8b9d240e3f. Ollama acessível em 127.0.0.1:11435 (PID 5352 na consulta), 16 modelos armazenados, nenhum residente. Revalidar antes de usar: o PID e a disponibilidade podem mudar.
- Modelos confirmados, prefixos de digest: qwen2.5:0.5b a8b0c5157701; qwen2.5:1.5b 65ec06548149; qwen2.5:7b 845dbda0ea48; all-minilm:latest 1b226e2802db. RAM disponível 7,30 GiB; espaço livre aproximadamente 235 GiB em A: e 230 GiB em D:. VRAM livre não medida. Não presumir modelos simultaneamente residentes.
- S01 não executado; E5 não instalado; corpus/tokenizador reservados pendentes; embeddings reais, YOLOX ONNX compatível e hash/imagens anotadas, ablações temporais e ganhos empíricos pendentes. Leitura integral de documentos pelo Codex incompleta. HN05 depende de superar recência simples; S03 precisa medir tokens/latência de todos os especialistas, factualidade e redundância. Manter laboratório.

## Organização obrigatória — Chat 1 e Chat 2
Identificação será atribuída explicitamente pelo operador após esta publicação. Nenhum agente se autodesigna, nem assume trabalho da outra frente sem transferência escrita. Ambos leem este índice, diretrizes integrais e os dois logs atuais antes de editar. Esta divisão substitui a regra anterior de não criar branches paralelas **para esta frente**: duas branches de trabalho temporárias, uma revisão cumulativa, uma única operação. Nenhuma arquitetura duplicada.

### Chat 1 — veículo, semântica e integração
Escopo exclusivo:
- S01: corrigir/validar benchmark 1000→4000 com tokenizador comum, corpus reservado, contabilização completa, comparação com LLM.
- S02: recuperação semântica CPU (MiniLM/E5), contratos de embeddings, seleção de blocos, aprendizagem de competências linguísticas. Manter interface compartilhada de entrada/saída; não alterar projeção HN nem campo WAVES.
- S03–S07: realizador neural econômico, integração cotidiana, aprendizagem persistente de construções, destilação de realizador próprio, meta 4×; só avançar após evidência e comparação simples.
- HN07: consumidor no veículo; HN09: consolidação de métricas conjuntas. Coordenar integração por rodada, CI compartilhada e índice CONTINUIDADE.md. Não editar código HN/visão do Chat 2 para resolver falhas sem acordo.
- Arquivos de responsabilidade: BRAIN/semantic_vehicle_expansion.py, semantic_vehicle_retrieval.py, respectivos testes, MOAC de linguagem (moac_vehicle.py, moac_discourse*.py, moac_semantic.py e testes pertinentes), novos módulos S*, documentos S01/S02/S03–S07, docs/CHAT_1_LOG.md. Alterações nos módulos compartilhados exigem acordo prévio.
- Branch de trabalho rodada R01: review/semantic-chat1-r01. Log: [CHAT 1](https://github.com/allyfranch84-blip/BRAINNET/blob/review/semantic-chat1-r01/docs/CHAT_1_LOG.md).

### Chat 2 — aprendizagem neural, FHRR, WAVES e percepção
Escopo exclusivo:
- HN01–HN03: projeção, protótipos incrementais, plasticidade de parâmetros, comparação real vs FHRR, retenção, abstenção e regressões.
- HN04/HN05a: replay temporal, fase, decaimento, calibração e comparação com recência simples. HN05b (frequência por dimensão/acoplamento) somente se ganho real demonstrado, não acumular experimentos.
- HN06: consolidação pelo REM existente, sem banco novo; HN08: alinhamento multimodal comprovado e criação supervisionada de especialistas perceptivos.
- K05c.0: validar YOLOX real (hash/arquitetura/head raw, imagens anotadas, latência e precisão), próximas fases visuais/temporais e integração audiovisual dentro dos contratos existentes. Não ampliar atuação/captura.
- Arquivos de responsabilidade: BRAIN/hn_*.py, test_hn_*.py, active_wave_field.py, wave_scope.py, waves.py e outros módulos WAVES/FHRR/percepção necessários sob revisão; visual_object_detector.py e testes, checkpoints HN/K05c, docs/CHAT_2_LOG.md. Não editar os módulos S*/MOAC do Chat 1.
- Branch de trabalho rodada R01: review/neuro-chat2-r01. Log: [CHAT 2](https://github.com/allyfranch84-blip/BRAINNET/blob/review/neuro-chat2-r01/docs/CHAT_2_LOG.md).

### Fronteiras e dependências
Chat 1 fornece ao Chat 2 embeddings com modelo/revisão/dimensão/convenção, amostras públicas rotuladas, split por fonte, IDs não privados e custo de extração. Chat 2 devolve candidatos/projeção versionada, métricas de retenção e temporalidade, limites, digest e contrato, sem autoridade. HN07 integra somente contratos validados. HN09 compara custo e qualidade de ponta a ponta. Nenhum dos dois altera BRAIN/BRAINNET.py, H-MEM/MCOA/P-DAG/REM compartilhados, roteador, configuração, permissões, GUI ou diretrizes sem registrar proposta, impacto, dono único e concordância prévia. Chat 1 é dono do arquivo de workflow compartilhado (.github/workflows/kernel-k05a.yml), CONTINUIDADE.md e integração; Chat 2 registra sugestões no próprio log. Nenhum reinício, controle físico ou autoimplantação.

## Rodada R01 — começar pelo bloqueio empírico
**Chat 1**: preparar corpus/tokenizador de referência verificáveis e ensaio S01 usando modelos já instalados e Ollama autorizado; comparar 0.5B/1.5B e 7B sequencialmente, medir disponibilidade de recursos, custo integral e qualidade. S02: comparação lexical/MiniLM/E5 CPU; baixar E5 apenas em cache isolado conforme ordem anterior e registrar revisão/hash. Entregar artefatos públicos/reproduzíveis de dados e contrato de embeddings ao Chat 2. Não avançar S03 sem evidência; quando possível, fazer um incremento pequeno que consuma resultados reais, não outro benchmark fictício.
**Chat 2**: rodar regressão HN05a e campo WAVES, preparar corpus temporal rotulado e controle de recência; solicitar embeddings ao Chat 1 ou usar os mesmos artefatos públicos sem modificar S02; avaliar HN01–05a e K05c.0 com pesos ONNX oficiais compatíveis. Registrar ausência de pesos, VRAM ou evidência; não inventar números. Se não houver corpus, preparar reprodutibilidade e declarar bloqueio. Evitar treino pesado enquanto Chat 1 mede Ollama; combinar janelas de teste local pelo log, sem reiniciar serviço.
**Aceitação R01**: cada frente entrega SHA, diffs, testes, evidência real ou bloqueio explícito, risco e rollback, e marca READY ou BLOCKED. Um bloqueio empírico não impede integrar correções de contrato seguras na revisão, mas impede declarar ganho neural ou promover capacidade não demonstrada.

## Protocolo de logs e integração por rodada
- Cada chat escreve exclusivamente seu log na própria branch ao assumir (ACTIVE), ao mudar hipótese/contrato, ao descobrir falha ou dependência (BLOCKED), ao concluir (READY). Ler o log do outro antes de começar, antes de alterar fronteira e antes de integrar. Logs não são comunicação automática: consultar os HEADs e links atualizados, não apenas o conteúdo da branch de base.
- Campos obrigatórios: rodada/identidade, SHA base e HEAD, objetivo, arquivos reservados/alterados, decisões com motivo, comandos e ambiente, resultados reais (mock/sintético/real separados), bloqueios, dependências/solicitações ao outro chat, riscos/rollback, próximos passos, estado. Não registrar dados privados ou credenciais.
- Branches de R01 partem da mesma revisão cumulativa após este documento. Cada chat faz commits pequenos somente na sua branch. Nenhum faz merge direto na operacional. Não reescrever histórico ou sincronizar árvores completas.
- Ao ambos marcarem READY ou BLOCKED com entrega segura, Chat 1 verifica HEADs, diffs e conflitos; combina em review/moac-semantic-expansion-s01 sem força, preservando ambos os históricos e logs. Rodar regressão cumulativa incluindo testes novos. Se falhar, manter candidato em revisão, registrar causa e devolver ao dono; não descartar a outra frente. Se um chat desaparecer, registrar último SHA e estado; operador decide substituto.
- Encerrar cada rodada imediatamente após integração e validação focal combinada, atualizar CONTINUIDADE.md com SHA/evidência, manter uma única versão candidata. Promoção à operacional quando autorizada e critérios aplicáveis cumpridos; instalação/restart requerem autorização própria. Não esperar todas as etapas futuras para integrar uma rodada válida. Criar branches R02 a partir da revisão integrada e atualizar links; preservar histórico anterior.
- Ordem Codex: ambas as frentes compartilham um único ambiente local autorizado, sem iniciar segunda instância Ollama; trabalho em clone/worktree descartável, sem modificar A:\\BRAINNET, bancos ou serviços. Pedidos de execução e resultado devem incluir dono/rodada/SHA. Não executar ensaios concorrentes que contaminem métricas.

## Retomada por outro chat
“Leia CONTINUIDADE.md da branch review/moac-semantic-expansion-s01, os dois logs da rodada e as diretrizes. Aguarde minha identificação Chat 1 ou Chat 2, assuma exclusivamente seu escopo e registre o início. Continue pelo bloqueio empírico e integre por rodadas conforme protocolo.”

## R01 — entrega documental consolidada / prioridade: aliviar Codex
- Operador informou sobrecarga do Codex. **Pausar novas solicitações locais independentes de ambos os chats.** Chat 1 coordena fila única; não repetir testes históricos nem interromper trabalho já em execução. Chat 2 deve consultar aviso no log Chat 1, registrar ciência no próprio log e usar revisão/CI hospedada quando aplicável. Não assumir que recebeu a mensagem até confirmar.
- Evidência recebida: 61/61 testes em 3,49 s, Python 3.12.10 Windows, clone isolado SHA 92fcfadf69e81cc00e3fc099012e243634143e6f, HN05a incluída. E5 revisão relatada 614241f622f53c4eeff9890bdc4f31cfecc418b3, sem pesos verificados/inferência. Não somar 55 e 61 testes. Sem ganho empírico de recuperação, retenção, fase ou expansão.
- Entrega documental Chat 1 09ace740bdc836c02855e3852dd09c972747496d: corpus piloto de 30 frases/6 categorias, 12 casos S01 de diagnóstico com fontes, contrato de embeddings e ordens focais. Entrega documental Chat 2 63251c10972dcca21a8c321e476802a4f2d0a723: 18 episódios temporais controlados, protocolo e receita de execução, diagnóstico do limite de margem contextual e metadados YOLOX, auditoria de posição com 36 apresentações pareadas dos mesmos 18 episódios e controle lexical JS (não inferência). Nenhum código funcional alterado; rótulos visíveis, dados não independentes, sem benchmark real. Ambos históricos preservados; nenhuma promoção operacional. Logs integrados: [Chat 1](docs/CHAT_1_LOG.md), [Chat 2](docs/CHAT_2_LOG.md); logs vivos nas branches originais acima. Ambos BLOCKED para evidência local; documentação pronta. CI cumulativa a consultar; não presumir resultado. Não abrir nova rodada nem emitir novas ordens enquanto fila local saturada.
- Fila atual: (1) aguardar retorno do trabalho Codex em curso, especialmente artefato real de embeddings E5 ou MiniLM, com revisão/convenção/dimensão/hash; (2) reutilizar entrega entre as duas frentes; (3) somente após liberação e disponibilidade, priorizar um caso S01 e replay temporal; (4) YOLOX real e corpus independente permanecem pendentes. Ordens anteriores são referências, não tarefas simultâneas. Nenhuma solicitação nova ao Codex nesta rodada.
- Ações remotas: revisar contratos e dados, usar CI existente para regressão quando aplicável, documentar falhas, evitar novos módulos sem evidência. Não alterar operação, instalar pesos ou reiniciar serviços. R01 consolidada documentalmente, validação empírica aberta; integração não significa capacidade operacional.
