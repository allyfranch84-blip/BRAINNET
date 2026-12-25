# DeskForge local R01 — grounding visual e trajetória própria

Base: `9a3bc13d10045b491810ff27868b452410cd24d0`. Escopo da revisão: janela externa observada, não automação irrestrita do desktop. Sem alteração do kernel mínimo, autoridade, bancos ou pesos.

## Evidência e contrato

- No PC Windows/RX 580 2048SP 8 GiB, Henrique relatou resposta visual no servidor local, entrada 998 tokens em 21 s e geração 97 tokens em 6,2 s. Depois corrigiu a saída para `pyautogui.click(0.4613, 0.9833)` e confirmou na tela que a posição do botão Iniciar era correta. Uma localização não comprova o fluxo completo de abrir Paint.
- O servidor também acusou 2262 tokens para contexto 2048 e houve travamento com pressão de RAM. Não se inferiu uma causa específica do travamento.
- O roteador situado continua usando inventário, intenção literal/funcional, UIA e resolução nativa primeiro. Por padrão, a lacuna de grounding na janela selecionada prefere DeskForge quando o catálogo local confirma sua disponibilidade; caso contrário mantém o VLM genérico. Não há segunda chamada pesada automática se falhar.
- Uma inferência independente contém uma captura atual da ROI registrada e a função solicitada (campo de composição, busca, edição, formulário, botão, link, seleção ou objeto). Não contém histórico de chat nem imagens anteriores; a captura não sai de `127.0.0.1:8080`. A memória de funções e o planejador existentes permanecem responsáveis pela intenção e pela continuidade.
- A saída decimal é validada, incluindo as coordenadas relatadas pelo operador. Inteiros/pixels, escala 0–1000, chamadas de outras ferramentas, código concatenado, saída truncada e prosa são rejeitados. Não se executa pyautogui. A pequena região de pixels em torno do ponto é apenas evidência de estabilidade, não caixa do controle. A propriedade e geometria são verificadas antes e depois. Uma hipótese de função não é prova factual.
- O cursor próprio reutiliza a rota atual, com progressão de jerk mínimo e portais entre monitores. Ao existir uma demonstração explícita nesta conversa (via comando `/mouse ensinar` já existente), a chave QFHRR de direção/distância seleciona, em hipótese limitada, uma forma relativa compatível entre até oito exemplos. A forma altera realmente a trajetória (teste de ablação), sem reproduzir identidade de botão, coordenadas antigas, cliques ou autorização. Curvas que sairiam do monitor são rejeitadas. Não há amostragem de mouse fora dos canais autorizados e nem novo banco. Os exemplos são da memória de sessão existente; persistência de perfis motores entre reinícios não está demonstrada. A temporização é uma curva matemática, não uma reconstrução exata da cinemática humana.
- A rota exige 3 GiB livres antes da captura e antes da requisição, usa um orçamento de inferência local e respeita cancelamento/revalidação. A checagem não é um limite absoluto de RAM/VRAM; recursos alocados pelo driver podem subir durante a chamada. A supervisão rígida de processos fica para uma integração específica com o supervisor existente, sem terminar um servidor que não foi iniciado pela BrainNet.

## Ativação no Windows (sem baixar novamente)

Servidor validado manualmente pelo operador: llama.cpp b13638 Vulkan. Acrescentar limites de cache à configuração; não testar simultaneamente outros modelos residentes em uma RX 580.

```powershell
$exe=Get-ChildItem 'A:\llama_cpp\b13638' -Recurse -Filter llama-server.exe | Select-Object -First 1 -ExpandProperty FullName; & $exe -m 'A:\Modelos\DeskForge\DeskForge-Q4_K_M.gguf' --mmproj 'A:\Modelos\DeskForge\mmproj.gguf' --device Vulkan0 -ngl 99 -c 2048 -np 1 -b 64 -ub 64 -fa on --jinja --reasoning off --image-min-tokens 1024 --image-max-tokens 1024 --no-mmproj-offload --cache-ram 0 --ctx-checkpoints 0 --cors-origins localhost --host 127.0.0.1 --port 8080
```

No PowerShell que inicia a BrainNet, a variável `BRAINNET_DESKFORGE` é opcional: ausente ou `auto` prefere DeskForge quando o servidor local confirma um único id contendo DeskForge em `/v1/models`; `1` força a rota sem alternativa genérica; `0` desativa. A consulta ao catálogo é limitada a 1 segundo, somente depois de surgir uma lacuna visual. O servidor local precisa estar ativo. A identidade é conferida novamente antes do envio da imagem. Nenhuma configuração local é modificada automaticamente.

## Validação e próximo passo

1. Abrir uma janela externa elegível, totalmente visível em um monitor; pedir em português a localização de um controle cuja função não é resolvida por UIA, por exemplo o campo de busca ou composição. Não capturar outra janela ou monitor implicitamente.
2. Verificar o trace `DESKFORGE_GROUND`, modelo, posição candidata e efeito apenas de leitura. Se pedir posicionamento do cursor próprio, confirmar chegada e que o ponteiro humano permaneceu independente.
3. Ensinar uma trajetória manual explicitamente pelo comando existente; testar novo alvo com direção e distância similares e observar `motion_profile=qfhrr_observed_shape` quando elegível; comparar com `minimum_jerk`.
4. Antes de promover, testar RAM/VRAM, latência, monitor negativo, mudanças de janela, alvo incorreto, texto em imagem, cancelamento e alvo sem UIA. Nenhum clique físico por uma coordenada de modelo. A rota geral de clique precisa de adaptador nativo e pós-condição verificável; menu Iniciar/shell fora da janela observada exige escopo específico ainda não integrado.

Fontes: [DeskForge model card](https://huggingface.co/docling-project/DeskForge-Qwen3.5-4B), [GGUF e projetor](https://huggingface.co/Hansda/DeskForge-Qwen3.5-4B-GGUF), [llama.cpp b13638](https://github.com/ggml-org/llama.cpp/blob/b13638/tools/server/README.md). Nenhum código de terceiros foi executado a partir de saída do modelo.
