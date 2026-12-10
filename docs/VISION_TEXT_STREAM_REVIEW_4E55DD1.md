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
