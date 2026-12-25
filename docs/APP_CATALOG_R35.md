# R35 — catálogo parcial e reconhecimento do resultado vivo

Recibo real de 25/12, R34: o Qwen3 0.6B selecionou open_application para Calculadora; a habilidade recusou a abertura porque o catálogo retornou somente oito entradas. Nenhuma ação emitida.

- Uma lista não vazia pode ser incompleta. Consulta AppsFolder sob demanda quando o alvo não consta do catálogo inicial; não usa fonte alternativa para mascarar ambiguidade. Cache separado; identidade duplicada com mesma chave não conta duas vezes.
- Se nenhuma fonte listar o alvo, o modelo já tiver selecionado a abertura e houver identidade independente para verificação (nome conhecido/processo ou caminho executável local enumerado), a habilidade pode pesquisar o nome solicitado no menu real. Isso não afirma instalação. Somente ativa resultado local UIA único, com categoria aplicativo, foco, posição e identidade revalidados. Não usa Enter cego, coordenada fixa, comando de shell ou busca web. O resultado final continua dependendo de janela/processo verificado. Referência de pesquisa nunca é comparada como AUMID.
- O recibo informa contagens, MISSING/AMBIGUOUS/BOUND, fonte e a primeira etapa sem confirmação. A aprendizagem segue condicionada ao efeito factual.
- Testes simulam catálogo parcial, alternativa, ambiguidade, busca sem resultado e sucesso com confirmação. Desktop real deve ser testado ainda.
