# R38 — categoria Sistema demonstrada na interface real

A captura fornecida por Henrique em 25/12 mostra a consulta "calculadora", a melhor correspondência "Calculator" com categoria "Sistema", uma área de detalhes que repete Calculator/Sistema e a opção normal Abrir. A R37 havia encontrado 138 controles, mas não havia confirmado a categoria/ação. A captura contém evidência concreta de uma categoria ausente; não demonstra ainda o efeito de abertura.

- Reconhecimento local de resultados aceita Sistema/System como categoria do item (não de um ancestral genérico), junto ao nome literal/alias do aplicativo. A mesma regra é utilizada no OCR e UIA. Resultados web continuam excluídos.
- Um painel de detalhes com opções padrão do shell não é um segundo resultado de aplicativo; suas opções não são confundidas com outros resultados. Somente a ação normal Abrir/Open é ativável, inclusive quando exposta como item de lista. Nunca seleciona Executar como administrador, abrir local, fixar ou outros comandos.
- Fixtures reproduzem apenas os rótulos e posições relativas relevantes da captura; não contêm nomes de documentos, imagem ou dados de chat. Testam vínculo da categoria e do botão, rejeição de web, e categoria Sistema em ancestral genérico. A execução real continua dependendo do PC.
