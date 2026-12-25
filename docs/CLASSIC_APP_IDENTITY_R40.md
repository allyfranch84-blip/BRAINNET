# R40 — identidade da Calculadora clássica

Evidência real: a consulta de processos no Windows mostrou `win32calc` com uma janela nativa intitulada Calculadora, enquanto ApplicationFrameHost correspondia a Configurações. A R39 buscava calc, calculator e calculatorapp, mas não win32calc. A ausência de vínculo explica VISIBLE_MATCHES_0 e APP_SCOPE_NOT_UNIQUE. Não foi uma falha da escolha da operação pelo modelo.

A identidade canônica agora inclui a variante clássica. A comparação de metadados do executável também aceita nomes canônicos equivalentes em idiomas diferentes, sem aceitar título de janela como prova de identidade. Testes reproduzem a presença dos dois processos, exigem uma janela exclusiva e mantêm rejeição de metadados incompatíveis. IDs de processo e janela reais são transitórios e não foram armazenados nas regras.

Pendente: confirmar no Windows real que a abertura recebe APP_WINDOW_VERIFIED, e só então executar uma tarefa dentro da janela e observar efeito. Não há alteração nas permissões de entrada.
