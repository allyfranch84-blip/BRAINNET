# R31 — abrir aplicativos é uma habilidade elementar

O LLM (Decider principal quando explicitamente ativo na conversa pública, modelo local auxiliar) seleciona a capacidade genérica open_application e um nome literal, sem receita específica para Calculadora ou VS Code. A interpretação local inicial é curta (160 tokens, até 25 s, sem thinking); somente uma proposta inválida permite uma tentativa aprofundada. A geração textual permanece separada. O catálogo de preços zero do Decider recebe cache volátil de 60 s, mas cada requisição mantém limites de custo zero e validação do custo reportado. A configuração pública é persistida por chat, nunca compartilhada com outros chats nem envia tela ou histórico. Falhas de serviço elegíveis podem acionar a interpretação local, sem fallback pago; abstenção semântica não é tomada como autorização.

A habilidade lê Get-StartApps (cache 120 s), vincula unicamente o alvo ao catálogo observado e executa o mesmo roteiro para qualquer aplicativo:
1. abrir Iniciar (observar transição visual; exigir foco real no shell somente antes de enviar texto). Se necessário, recuperar o foco pela pesquisa do Windows, sem repetir a tecla que alterna Iniciar;
2. digitar o nome do aplicativo no teclado confirmado. Ainda não é prova do resultado;
3. localizar o resultado local pelo nome e categoria Aplicativo, revalidar identidade/UIA/ponto, invocar uma vez;
4. confirmar a janela real em primeiro plano por identidade de processo, AppUserModelID ou caminho executável enumerado. Um resultado incerto não é repetido.

Não executa comandos construídos por modelo, URLs, resultados web ou coordenadas estimadas. O inventário não constitui autorização. Os recibos tipados são emitidos e registrados separadamente no diário de experiências existente, sem títulos de janela, texto da tela ou caminhos. Somente uma abertura com efeito confirmado admite experiência motora reutilizável; a recuperação de um plano não dispensa revalidação.

Esta rodada entrega a capacidade reutilizável, não a conclusão automática de projetos completos no VS Code. O próximo planejador de projetos poderá chamá-la como pré-requisito; o teste nativo no PC ainda depende de execução real.
