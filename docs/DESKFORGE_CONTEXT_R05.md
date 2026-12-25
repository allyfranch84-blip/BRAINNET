# DeskForge R05 — contexto independente e evidência compacta

A consulta de ponto não envia histórico de conversa nem quadros antigos.
O texto anterior que afirmava sempre "first step" foi substituído por
"No verified prior action for this task and window" quando não há recibo
qualificado. O orçamento existente `SharedTaskBudget` recebe uma projeção
volátil, no máximo três códigos de etapas de motor verificadas. O produtor
é `_run_remembered_plan` imediatamente após o retorno do executor local,
não a declaração de um modelo. Exige despacho confirmado e código real
APP_WINDOW_VERIFIED ou TARGET_HIT_VERIFIED (no segundo caso também o
recibo de motor individual). Não inclui clique/rolagem com somente
INPUT_SENT, simulação, candidato, contexto ancestral, resposta de professor
ou rota memorizada sem nova execução. Não registra o conteúdo de janelas,
alvos, nomes, coordenadas ou imagens. A identidade interna HWND/PID/started
liga a projeção exclusivamente à mesma instância atual de janela e não é
enviada ao modelo; outra tarefa ou instância não recebe passos anteriores.
A visão de prévia sem identidade de janela jamais recebe o histórico motor.
Um pedido cotidiano isolado geralmente não tem etapas anteriores, pois o
roteamento atual é de operações únicas; não se afirma fluxo complexo
multietapas já demonstrado. O registro não concede autoridade, não substitui
validação de tela e não altera a memória abstrata FHRR existente.

O helper compartilhado `deskforge_request` envia uma imagem atual e uma
mensagem de tarefa, com pré-admissão de catálogo/slot, prazo/cancelamento
antes do POST e após retorno. O parâmetro llama.cpp `cache_prompt:false`
solicita não reusar cache; não apaga slots alheios nem faz segunda consulta
se um servidor externo não respeitar o parâmetro. A separação lógica do
contexto não depende de suporte ao parâmetro. O uso efetivo de cache é
informado apenas se o servidor fornecer cache_n/cached_tokens; caso
contrário permanece desconhecido. Veja
[documentação oficial do llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).
A interface suporta prompts delimitados de descrição (até 256 tokens,
schema opcional), sem executar a resposta. Eventos PROCESSING no preflight,
INFERENCE_RUNNING somente na fronteira do POST com ID exato observado,
INFERENCE_FINISHED/FAILED depois de resposta/erro. Slot ocupado não
consome contagem de inferência. A reserva de visão continua antecedendo
a admissão, e nenhuma afirmação factual é feita pelo código de contexto.

Teste real necessário: observar payload local de uma ação composta
e verificar o número de códigos realmente anteriores, além de latência
e cache_n em b13638. Os testes automatizados usam produtor real do bridge
isolado, orçamento e transporte simulados; não verificam o modelo/GPU
nem execução física no Windows.
