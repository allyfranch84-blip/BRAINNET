# R45 — intenção semântica antes de escolher controles

Relatos em 25/12: a mesma intenção formulada com "da calculadora" e "na calculadora" tomou rotas diferentes. Um acionamento simples gerou Limpeza de memória e sete acionamentos do 1; o primeiro invocador recusou a operação antes de entrada (ValueError). Uma saudação foi enviada ao interpretador visual e rejeitada.

- A tradução geral passa a oferecer duas capacidades distintas: operação interna de aplicativo e acionamento de um único controle. O LLM seleciona a capacidade, o aplicativo e, se possível, a referência do controle. Uma referência literal é somente evidência de vínculo com o objetivo e com a janela/controle nativos, não uma expressão que determina intenção.
- O Bridge não seleciona o planejador de botões por preposições; nomes de entidades atuais ajudam a recuperar contexto e reservar orçamento. O resultado do intérprete semântico encaminha a tarefa ao planejador existente, sem autorização implícita.
- Uma referência literal única selecionada pelo LLM e corroborada pela UIA pode vincular um controle sem nova geração ou DeskForge. A capacidade de acionamento único impõe no máximo uma operação. Negações, controles proibidos, referências concorrentes e janelas ambíguas continuam bloqueadas.
- Para os demais planos, um modelo local revisa o objetivo contra a sequência completa e sua cardinalidade antes de focar a janela ou despachar entradas. Se houver outro modelo pequeno compatível, a revisão usa a recuperação existente que prefere modelo distinto. Concordância de modelos não é prova factual; o resultado continua condicionado à observação do efeito.
- Uma interpretação inválida de conversa sem referência operacional recupera somente resposta textual, nunca uma ação.
- Foram preservadas as rotas verificadas de abertura de aplicativos, observação e cursor; nenhum mecanismo de segurança UIA/foco foi retirado.

Testes sintéticos cobrem ordem gramatical distinta, cardinalidade de um acionamento, sequência incorreta de oito ações, referência inventada, revisão e fallback de conversa. A inferência real dos modelos e o ValueError do executor no Windows do usuário ainda requerem reteste.
