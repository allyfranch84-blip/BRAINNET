# R25 — Perplexity Decider V1.3 (free) como roteador e planejador público

Modelo exato: `perplexity/pplx-decider-v1.3:free`. [Ficha oficial](https://openrouter.ai/perplexity/pplx-decider-v1.3:free) e [Decisions API](https://openrouter.ai/docs/guides/features/decisions). Não é um gerador de respostas de chat: seleciona opções probabilísticas previamente definidas e extrai referências. Usar POST /api/v1/decisions, não chat/completions. O kernel continua controlando o grafo real de ações.

## Uso
Em Configurações > Chaves API, cadastre a chave OpenRouter individual Decider ou use a chave OpenRouter padrão existente. No chat comum, selecione Roteador local para alternar a próxima mensagem para **Decider: público**, ou envie `/decider publico :: clique no botão para abrir o menu iniciar`. O seletor afeta uma mensagem e volta a local. Sem histórico, tela, arquivos ou informações privadas no request; não enviar conteúdo confidencial. O modo local permanece disponível. A chave não vai ao GitHub. Não há ativação permanente de egress de conversas privadas.

## Decisão e planejamento
Um request decide capacidade, estratégia e eventual alvo literal. As distribuições válidas e coerentes devem satisfazer margens de confiança, sem que probabilidades constituam autoridade. A estratégia escolhe um plano tipado de etapas (observar, vincular, executar, verificar; sequência dependente; responder; descoberta; abstenção). O consumidor é o roteador/planejador local existente: comandos nativos, visão, navegação, editor e diálogo. Uma sequência web já vinculada pode ser executada pelo consumidor existente sem reinterpretar em outro LLM. Projetos e planos complexos ainda exigem decomposição local; não se declara que Decider gera código ou planos arbitrários. Decisão recusada/HTTP/credencial/preço incerto não dispara atuação nem fallback pago; use modo local.

A interface mostra a capacidade, estratégia, confiança reportada, etapas propostas e estado do registro; eventos aios:reasoning registram a decisão, não raciocínio interno do modelo. Recibo mantém distribuição e alternativas tipadas. O request valida catálogo público com modalidade Decisions, modelo e preço zero, restringe provedor Perplexity sem fallback, data_collection deny e max_price=0, exige comprovante de custo zero. Cotas e disponibilidade continuam externas.

## Memória e mielinização experimental
Tabela decider_routes no diário SQLite local de experiências em %LOCALAPPDATA%\\BRAINNET. Registra no máximo 512 decisões (hash da solicitação pública, rótulo, estratégia, confiança, fonte, resultado), sem copiar texto/alvo ou imagens. Decisões sem efeito independente são diagnósticos, não habilidades. Primeiro caso com reutilização: menu Iniciar, três efeitos despachados e confirmados em episódios distintos pelo professor, mesmo objetivo literal, estratégia e método. A quarta pode ignorar nova chamada Decider, reaplicando a capacidade sob novo contexto e autorização. Exploração periódica e falha invalidam o uso barato. Nenhum outro objetivo ganha replay por similaridade. A persistência e reutilização são testadas em banco temporário; não são treinamento neural nem prova física do Windows.

## Testes reais
1. `/decider publico :: clique no botão para abrir o menu iniciar` com menu fechado. Veja a capacidade selecionada, confiança e efeito. Se a API rejeitar, preserve o código HTTP/diagnóstico, sem chave.
2. `/decider publico :: descreva o que está no monitor 1` (somente essa frase vai à Perplexity; captura e DeskForge locais).
3. `/decider publico :: oi` para conversa local após roteamento.
4. Para teste de memória, use três episódios distintos com menu fechado, verifique o efeito real e reinicie. A próxima solicitação idêntica deve reutilizar somente se houver três recibos válidos, sem chamada remota.

CI valida transporte simulado, política de custo, contrato probabilístico, abstenção, consumidor local e reabertura do diário. A chave real, latência, decisões linguísticas e as ações nativas continuam pendentes de teste no computador do operador.
