# R36 — reconhecer resultado real e ativar com Abrir ou Enter

Recibo real R35: menu Iniciar abriu e a busca Calculadora foi digitada; a etapa select_app retornou LOCAL_APP_RESULT_NOT_UNIQUE. O modelo 0.6B escolheu a habilidade correta.

- O reconhecimento passa a ler a árvore UIA do shell e a vincular o nome e categoria aplicativo mesmo quando estão em elementos filhos separados. Nomes de resultados web não autorizam abertura. Controles de grupo não são tratados como alvos sem evidência de foco/seleção; elementos aninhados são agrupados.
- Um botão Abrir é aceito somente em um painel local com referência literal ao aplicativo e categoria comprovada, sem outros resultados conflitantes. Se não houver, usa a linha específica reconhecida. Invoca pelo UIA, ou envia Enter uma vez se o resultado realmente tem foco ou está selecionado e a busca correspondente tem foco confirmado. Também pode focar a própria linha e reverificar antes de Enter. Nenhum clique cego ou shell command.
- Após a ativação permanece a verificação real de janela e processo; nada é aprendido apenas pelo despacho. O recibo inclui contagem de controles e alvos, não o texto de toda a tela.
- Testes incluem rótulos aninhados, painel Abrir, resultado web, duplicatas e a entrada real do método select_app com controles simulados. Windows de Henrique precisa validar o efeito.
