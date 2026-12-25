# R15 — Seleção de fonte em links observados

Recibo Windows: a pesquisa de maçã abriu o navegador e a leitura identificou trecho de resultados. O pedido "clique no link da wikipédia~" falhou com INVALID_RESPONSE. O caminho anterior interpretava um rótulo exato, mas "link da Wikipédia" é uma relação de fonte, não o título completo do resultado.

- A decisão explícita de clicar já existente passa o argumento de fonte ao observador DOM. O alvo é resolvido exclusivamente pelo rótulo exato ou pelo nome literal da entidade correspondente ao domínio registrável do href observado. Uma URL gerada pelo modelo, subdomínio enganoso, parâmetros de redirecionamento ou outra identidade não podem decidir o destino. Em página de pesquisa, somente resultados com cabeçalho visíveis são elegíveis para relação de fonte. Se mais de um corresponder, peça título/posição. Se nenhum for observado, informe ausência na região, não invente nem abra site alternativo. Não há busca automática além do viewport neste incremento.
- Reobserve o mesmo alvo e rolagem, aplique política de URL e anúncios, use o único cursor Chromium existente e verifique hit-test antes do gesto. Despacho não é carregamento confirmado; identidade oficial não é afirmada.
- A via semântica contextual ganhou `follow_named_link`, um argumento literal do pedido atual, e JSON schema /api/chat compacto. Perguntas, negações, ações sem autorização e domínios inventados não executam. Não ampliar regex de frases.
- /checkup mostra o último estado do DeskForge manual separadamente do supervisor de inferência geral. Instanciação de componentes não comprova capacidade nem justifica inicializar memória e módulos pesados.
 
Testes de contrato: referência em português com acento e pontuação, href observado, subdomínio enganoso, fonte ambígua, anúncio, mudança do DOM, esquema, execução da via literal sem gerador de texto. Ações e resultados são simulados; validar navegador real e o resultado visível no Windows.
