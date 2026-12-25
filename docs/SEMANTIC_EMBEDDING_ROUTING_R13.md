# R13 — Roteamento semântico por representação vetorial e aterramento do objetivo

## Evidência
Na instalação Windows o modelo brainnet-qwen3:0.6b-q8 terminou a inferência com 21 tokens e 63 caracteres; o Kernel declarou INVALID_OBSERVATION_GOAL em 3,578 s. O JSON bruto não está disponível nesse recibo. O contrato anterior rejeitava "observe" com alvo literal ou natureza física, embora ambas fossem propostas plausíveis para a mesma operação. Também a recuperação específica reutilizava o prompt amplo. O usuário solicitou uso de embedding e confirmou qwen3-embedding:0.6b-q8 ativo; outros encoders não confirmados.

## Contrato
1. Para pedidos que já exigem interpretação semântica (não comandos determinísticos existentes), consultar o catálogo Ollama local atual. Preferir qwen3-embedding:0.6b-q8; alternativas instaladas somente, dentro de limites de tamanho, RAM e orçamento. Sem download. Executar /api/embed em CPU, lote de descrições de capacidades e pedido, até 5s. Cache apenas vetores de capacidades por identidade/digest, nunca a consulta. Similaridade cosseno top 3 entra no prompt; não é decisão, autorização nem verificação.
2. O gerador continua responsável por classificar a finalidade e alvo. "observe" com natureza digital ou física e referência literal ao monitor é refinado para observe_screen pelo contrato da entidade; uma referência numérica explícita única pode completar o argumento omitido. Não há ampliação das expressões de frases de comando. Não inventar ID, não aceitar negação, alvo concorrente, monitor inválido ou referência não resolvida. Página web segue o mesmo consumidor anterior; ambiguidade de monitor não cai na página.
3. INVALID_OBSERVATION_GOAL entra na recuperação curta com outro gerador pequeno quando disponível. Registrar a classe proposta, natureza e estado do alvo sem armazenar JSON bruto; exibir também primeira tentativa quando houve recuperação.
4. Inventário de capacidades declara separadamente leitura geométrica/OCR e descrição semântica do quadro físico. DeskForge continua o observador, e não o tradutor de ações.

## Evidência e limites
Testes de contrato, catálogo, transporte CPU, ranking e encaminhamento com vetores/respostas simuladas. **Não são benchmark de compreensão do encoder instalado**. Em Windows verificar o modelo utilizado, candidatos, tempo, propósito real e saída no monitor explicitamente escolhido. Não usar similaridade isoladamente para movimentação, clique, captura ambígua ou envio. Se encoder indisponível ou com pressão, continuar o tradutor, não abortar. Nenhuma ação nativa em CI.
