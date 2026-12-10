# Revisão de integração visual, geração e interrupção — 2026-12-10

Base remota confirmada: `4e55dd127d3d9a1aba8a90fe97bf22211746f83f`, branch operacional `review/moac-integracao-cotidiana`. Revisão isolada, sem promoção operacional e sem alteração de main, pesos, bancos ou configurações. Sem acesso ao Windows, aos logs D:, à GPU, ao Ollama local e ao supervisor. Clone integral no ambiente de revisão indisponível por falha DNS.

## Alterações candidatas

- inference_backend: solicita think=false exclusivamente ao alias textual brainnet-qwen35:4b-q4, tanto em chat como generate. A escolha de modelo e as chamadas de planejamento explícito permanecem. O suporte efetivo do template Ollama precisa ser testado. Detector conservador REASONING_LOOP: três linhas substantivas repetidas dentre as 64 recentes, apenas no canal thinking antes do conteúdo ou em conteúdo com a abertura específica Thinking Process:; não verifica verdade nem raciocínio geral, não armazena texto bruto. A interrupção não garante uma resposta final nem realiza retry.
- conversation_router: método explícito conciso para tarefas complexas, resposta direta para triviais, instrução para evitar revisões repetidas.
- MasterShell e moacStream: snapshot síncrono do stream aceito, preservação de conteúdo parcial da tarefa ativa após confirmação de parada, marcação CANCELLED e distinção de prévia procedural não verificada. Não consolida o canal thinking como resposta. A persistência pela GUI/arquivo precisa ser comprovada no Windows, assim como a correlação de eventos e as corridas de cancelamento.
- validate_model_artifacts: tamanho e SHA-256 opcionais e independentes para modelo e projetor, sem afirmar compatibilidade. Os ensaios multimodais devem fornecer os quatro valores esperados a partir de metadados oficiais fixados. Nenhum novo modelo está selecionado automaticamente; não há adaptador novo de coordenadas nem de ações nativas nesta revisão.

## Evidências limitadas

- 3 testes Node isolados executados sobre cópia do moacStream.mjs com blob Git idêntico 74573e8ae83344714272280045f61afe493b310d: conteúdo parcial sem thinking, prévia marcada e lacuna, fragmentos tardios. 
- 4 testes Python isolados sobre recortes do código publicado (comprimento e FNV conferidos): repetição nativa, preâmbulo vazado, conteúdo comum repetido não bloqueado, validação de par com tamanho/hash incorretos e ausência de projetor. Fixtures sintéticas e exceções substitutas; não é o backend completo.
- Testes adicionais incluídos em BRAIN/test_inference_backend.py e src/components/shell/moacStream.test.mjs. Não foi possível executar regressão integral nem build da GUI ou inferência real. Nenhuma medida de ganho de latência ou qualidade.

## Próximo gate, obrigatório antes de promover

1. Conferir HEAD local/remoto, árvores limpas e alterações concorrentes. Trabalhar em worktree de revisão.
2. Executar `python -m pytest -q BRAIN/test_inference_backend.py` a partir da raiz; na raiz da GUI, `node --test src/components/shell/moacStream.test.mjs`; executar build e regressões existentes.
3. Repetir pergunta "como fazer macarrão" no alias Qwen3.5, comparar baseline e think=false: tempo, tokens, canal final e completude, verificar efeito de REASONING_LOOP e não confundir diagnóstico com recuperação. Medir também tarefas complexas com plano explícito. Interromper streaming durante resposta e durante prévia; confirmar persistência após troca de chat/reinício; testar ausência de texto e corrida de resposta final.
4. Conferir downloads (D:\\Modelos\\BRAINNET-Visao\\retomada.log e D:\\Modelos\\OS-Atlas-Base-7B\\download.log). Para cada par exigir hashes e tamanhos esperados e revisão de origem, depois verificar runtime Vulkan isolado com imagens sintéticas/públicas. 
5. Qwen3.5-4B visual: alias distinto do textual; descrição e OCR assistido. Confirmar suporte real a imagens e projetor em /api/chat ou adaptador multimodal local existente. 
6. OS-Atlas e ShowUI: par verificado e adaptadores de coordenadas nativas com alvo ausente, ambiguidades, limites e offsets; não usar o parser de classificação de recortes para caixas. UI-TARS: adaptar proposta nativa ao contrato parse_ui_action, jamais executar durante avaliação, validar autoridade e efeito separadamente.
7. Selecionar automaticamente somente modelo validado por tarefa e backend; manter escolha explícita, qwen2.5vl:3b e demais modelos com consumidores, inclusive huihui_ai/qwen2.5-abliterate:7b. Não apagar pesos nesta revisão. 
8. Promover por fast-forward apenas após regressão e verificação real; confirmar SHA iniciado, aliases, consumidor, fallback e recibos. Se houver divergência de HEAD, reconciliar sem reverter alterações concorrentes.

Esta revisão não demonstra integração de nenhum dos quatro novos modelos visuais, aprendizado de uma rede especializada ou aceleração real. O detector aborda apenas um padrão de repetição e não corrige automaticamente todos os erros de planejamento.


## Continuação — recuperação de geração (10/12/2026)

- Base operacional remota ainda `4e55dd127d3d9a1aba8a90fe97bf22211746f83f`; alterações anteriores preservadas. Revisão sem merge, instalação ou restart.
- `c5d090d`: backend retém o preâmbulo específico Thinking Process: antes de publicar CONTENT, inclusive quando dividido entre fragmentos; resposta normal curta ambígua é liberada no término. O diagnóstico distingue loop interrompido sem confirmação remota e resposta inútil após marcador terminal observado. A heurística não detecta todo raciocínio defeituoso e pode rejeitar respostas legítimas com esse preâmbulo.
- `d5e7481`, `da96a13`, `901f3d3`: no caminho de conversação somente leitura do veículo auto, uma tentativa textual adicional no mesmo alias é permitida apenas para pergunta independente, sem notas, associação ou prévia, com término remoto confirmado, nenhum trabalho remoto pendente, pelo menos 15 s e 128 tokens restantes. Limite de 1024 tokens e 90 s, dentro do orçamento original. Sem repetição automática de ação, sem troca do modelo selecionado, sem retry recursivo. Recebimento de resposta não é validação factual. Resposta parcial mantém estado INCOMPLETE. A tentativa utiliza prompt curto e resposta não streaming. A primeira falha continua contabilizada; não há garantia de recuperação em loop interrompido precocemente.
- `901f3d3`: remove inventário de capacidades de perguntas informativas independentes na rota auto direta, preservando contexto para tarefas situadas; todas as chamadas da rota conversacional recebem evento de cancelamento da tarefa.
- `91407c0`, `ececeb3`, `a4ca1cd`: diagnóstico REASONING_LOOP no journal existente, finalidade da nova etapa no trace, exclusão do preâmbulo defeituoso histórico dos prompts conversacionais sem apagar conversas. Resposta recuperada bloqueada para assimilação factual automática. Não há atualização de pesos ou aprendizagem neural demonstrada.
- `bebcdba`, `38517b9`: novos testes de backend, orçamento, histórico e recuperação.

Validação desta rodada: git ls-remote falhou por DNS. Executados sete grupos de asserts Python em recortes dos arquivos publicados, com fingerprints FNV-1a dos recortes conferidos (classes de erro/guard 74c1547e, política 67078063). Passaram: preâmbulo dividido e quarentena, prefixo comum curto, thinking sem resposta terminal, repetição nativa e vazada sem confirmação, texto comum repetido, admissão de recuperação com orçamento sintético e preservação do pedido no prompt. Não foram executadas as suítes integrais do repositório; o teste de orçamento isolado utilizou snapshot simulado, não o Kernel. Sem evidência de redução real de latência, sucesso de recuperação no Ollama, integração dos quatro VLMs ou persistência na GUI Windows.

Gate seguinte: executar os testes publicados (incluindo `BRAIN/test_reasoning_recovery.py`), regressões de conversação, streaming, orçamento e visão; repetir o caso original com modelo real e verificar terminal, resposta, recibos e persistência. Medir custo total de ambas as tentativas, não apenas tokens úteis. Só então avaliar promoção fast-forward e reinício. Não retirar modelos nem declarar pesos/projetores verificados sem acesso aos arquivos locais.
