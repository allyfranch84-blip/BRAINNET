# R04.4 — Resolução de entidade independente do efeito

## Evidência real recebida
- /intencao coloque o gemini: Qwen2.5:7b retornou effect=access, kind=physical, target=gemini; saída válida, stop, 15 tokens, 17188 ms. O efeito e alvo foram compreendidos; a natureza da entidade foi classificada incorretamente.
- /intencao abra a mente: effect=answer, kind=abstract, target vazio; stop, 13 tokens, 2937 ms. Não há evidência suficiente para atribuir a diferença de latência exclusivamente ao carregamento do modelo.

## Alteração
- O efeito desejado e a classificação de entidade deixam de constituir uma decisão indivisível. entity_resolution.py consulta aliases de capacidades existentes, destinos web já registrados ou literais validados, e o rótulo do host carregado. Esses sinais são candidatos, não identidade ou disponibilidade comprovadas.
- Quando um acesso não digital não possui esses sinais, realiza no máximo uma revisão de tipo com o orçamento restante, utilizando trechos públicos já disponíveis no cache, se existirem. Não dispara nova pesquisa externa. A revisão é hipótese do modelo; conflito não prova identidade.
- intent_translation.py conserva efeito e alvo originais; expõe hipótese inicial, revisão, sinais, títulos públicos e ausência de autoridade. Diagnóstico não cria plano.
- browser_task_plan.py não encaminha automaticamente hipótese de acesso físico para rota antiga; mantém informação sobre o objetivo e a incerteza. Acesso digital inferido continua sujeito ao fluxo supervisionado existente. A compreensão figurativa não passa por resolução de acesso.
- Nenhuma URL ou regra nova específica do Gemini. Nenhuma alteração de modelo configurado, GUI, supervisor, memória persistente, perfis ou dependências.
- /copy açç não foi alterado: /copy e /copy all são comandos já registrados para o histórico; texto arbitrário não é argumento suportado.

## Verificação executada
81 testes passaram em 0,12 s (69 anteriores e 12 novos) em /tmp/brainnet_entity_grounding. São testes isolados com respostas de inferência simuladas e dependências parciais/doubles; não representam acurácia do Qwen real.
Conferência de blobs: entity_resolution.py daf51cdbe32dd7c3356b3d99cb0f04cc4db05d0b; intent_translation.py b725319aca70a958f598c4f750e5c9311d625bc2; test_entity_resolution.py f509bd83e091368de7e031cc99affeb16592aa69. Trecho deliberate: 4309 caracteres, FNV-1a 857993941, idêntico ao GitHub. Função peek_wikipedia_extracts reproduzida no ambiente isolado. O teste de expiração inicialmente falhou no limite de 1800 s por arredondamento de relógio de ponto flutuante; fixture ajustada para 1801 s, nova execução integral aprovada.
Não foi possível obter checkout completo pela rede do ambiente. Não foram executados testes de integração do Kernel Windows, Ollama real, navegação real ou sincronização local.

## Próximo teste real
Executar /intencao coloque o gemini e verificar a nova linha Entidade, sobretudo initial_kind, review_kind, status e evidence. A revisão pode continuar errada ou inconclusiva. Não iniciar R05 nem declarar correção sem essa evidência. Depois testar comando natural, sem considerar proposta de plano como ação efetiva.
