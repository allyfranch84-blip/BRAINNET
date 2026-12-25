# R41 — plano por rótulos observados e memória visual de botões

R40: duas aberturas da Calculadora clássica confirmadas por processo. A tarefa interna falhou antes de qualquer entrada, na validação do plano do modelo. A causa específica da saída inválida não foi registrada na versão anterior.

- O modelo local recebe rótulos reais, e não índices abstratos, com enumeração limitada aos controles atuais. Repetições explícitas são preservadas. Uma tentativa alternativa é admitida antes de qualquer entrada, no mesmo estado observado. As razões de falha são discriminadas e os rótulos observados constam do recibo; não se executam nomes inventados. A previsão de resultado é informativa e não concede autoridade.
- DeskForge pode ensinar um ponto de um botão planejado por tarefa: imagem somente da janela delimitada, hipótese de ponto reobservada por pixels e hit-test UIA independente. Só se salva o ponto relativo quando corresponde ao botão nativo exato. O armazenamento local guarda hashes de aplicativo, layout e controle, coordenada normalizada, sem imagem, texto, caminho, PID ou autorização. Um ponto reaproveitado passa novamente por hit-test; se o layout divergir, ele não é usado. Um erro do professor não é aprendido. Não se abre uma instância nova do modelo por botão.
- Esta é memória de atenção espacial, não evidência de sucesso semântico. A atuação continua por Invoke nativo, sem mouse físico, reobservando o estado após cada etapa. Um ensino visual por tarefa limita o custo; controles adicionais podem ser ensinados em experiências posteriores.

Pendente: teste real da tarefa com a Calculadora aberta, identificação dos rótulos e efeito de cada etapa, confirmação de persistência e reaproveitamento do ponto. Testes CI são simulados.
