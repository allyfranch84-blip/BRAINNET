# R16 — Decisão de capacidade semântica e recibo de navegação

## Evidência Windows
"descreva o que está no monitor 1?" recebeu primeira tradução TRANSLATED e reconsideração no_action/none/LITERAL, fim stop em 3,4 s. Isso não comprova timeout naquela chamada; comprova contrato contraditório. "clique no primeiro link" retornou TARGET_CHANGED, e paráfrases com "novamente"/um caractere extra não chegaram ao consumidor.

## Mudanças
- O tradutor recebe a lista de capacidades, ranking vetorial e contexto delimitado. Seu JSON tem apenas capability e target; effect/kind são compilados pelo Kernel e não precisam ser adivinhados. Uma visão física e uma única seleção de link têm capacidades próprias. Os formatos anteriores permanecem aceitos por compatibilidade. O texto do usuário vai ao final, sem padrões de frases novos.
- Vínculo de posição ordinal depende do objetivo escolhido semanticamente e de somente uma posição literal na mensagem. A aba carregada, autoridade de clique, negação, pergunta, ações concorrentes e hit-test continuam verificadas. O consumidor recebe a etapa tipada diretamente, sem uma segunda inferência de plano web. Uma referência literal ordinal que não corresponde a um título passa ao mesmo seletor.
- FAST/AUTO com inferência breve usa JSON compacto; DEEP e recuperação podem usar deliberação nativa do híbrido Qwen com até 512 tokens e 55 s, limitada pelo prazo compartilhado. Sem passagem compulsória a 4B. Não há garantia de conclusão em modelo pequeno; telemetria distingue stop, truncamento, erro e deliberação nativa. Ranking vetorial não concede autoridade.
- A investigação encontrou corrida: NavigationStarting apagava o pointer_job logo após o despacho, antes da consulta. Agora mantém recibo estritamente do mesmo job, URL, geração e por até 10 s, quando **duas** transições do clique foram enfileiradas. Esse recibo não prova carregamento e não autoriza repetição; o destino precisa ser observado de forma independente.

## Limites e validação
Testes de contrato e transporte simulado em CI. Ainda não medimos a compreensão dos modelos reais nem a execução do ponteiro no WebView2 do usuário. As regras que validam argumentos e autorizam efeitos continuam independentes da semântica. Não substituir por ampliação de frases em regex.
