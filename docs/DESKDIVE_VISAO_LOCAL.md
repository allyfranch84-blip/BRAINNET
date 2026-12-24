# Visão local com DeskDive

Integração experimental com [DeskDive f785829](https://github.com/lymvista/DeskDive/tree/f78582940922687d727d3e1aeb32cf0653a5b3db). Requer um executável local confiável compatível com `deskdive mcp --headless` e MCP 2025-06-18. A BrainNet não instala o DeskDive.

## Ativação para uma sessão

Encerre a instância anterior. No PowerShell, ajuste o caminho e inicie a BrainNet no mesmo terminal, incluindo o supervisor caso ele seja usado.

```powershell
$env:BRAINNET_DESKDIVE_EXE = 'C:\Ferramentas\DeskDive\deskdive.exe'
$env:BRAINNET_VISION_BACKEND = 'deskdive'
```

Para voltar à captura padrão, defina `$env:BRAINNET_VISION_BACKEND = 'mss'` e reinicie a partir desse terminal.

## Alcance e verificação no Windows

- Somente a prévia e a observação direta de texto e formas usam este adaptador. A prévia reutiliza um processo com meta de cinco quadros por segundo. Movimento e rastreamento continuam dependendo das análises da BrainNet. Movimentos rápidos podem escapar entre quadros.
- O cliente pede uma imagem do monitor inteiro por vez. A região marcada é recortada localmente. O adaptador usa somente a ferramenta `desktop_observe`. Aplicativo e título continuam usando as janelas do Windows. A captura de fundo independente mantém a configuração anterior.
- Com dois monitores, escolha o 1 a 480p e desenhe no Paint um retângulo preto à esquerda, um círculo azul à direita e SOL 42. Pergunte pelas formas, cores, posições e texto. Confira o indicador DeskDive e o número do quadro na resposta. Repita com outro texto no monitor 2 e verifique o isolamento.
- Marque uma região, mova uma forma e confira a percepção de movimento. Pare a prévia e confira o encerramento do processo filho MCP. Teste também a pergunta direta no chat sem prévia.
- Se o caminho for inválido, a resposta deve indicar DESKDIVE_EXE_REQUIRED. Uma resposta recusada, um monitor divergente ou um tempo excedido interrompem a leitura por essa via sem recorrer automaticamente à captura padrão.

Os testes automatizados usam um servidor substituto por pipes e não certificam a execução nativa no Windows.

## Seleção de alvos com um modelo de texto local

No mesmo PowerShell, antes de iniciar a BrainNet, informe o nome exato de um gerador local instalado no Ollama. Confira o catálogo com `/modelo listar`. Exemplo para uma instalação com esse alias local

```powershell
$env:BRAINNET_AIOS_MODEL = 'brainnet-qwen3:0.6b-q8'
```

Use a Conversa principal, fora da prévia, com o Paint visível no monitor solicitado.

```text
/aios localizar monitor 1 forma círculo azul
/aios apontar monitor 1 forma retângulo preto
/aios localizar monitor 1 texto SOL 42
```

Cada pedido inicia uma observação nova. O modo forma extrai figuras simples. O modo texto usa OCR e pode incluir rótulos privados do monitor. Use somente um servidor Ollama com modelos locais e sem encaminhamento externo. O cliente envia o alvo e até 16 descrições numeradas ao servidor de loopback. Nenhum JPEG integra o pedido de inferência. O modelo deve escolher um único índice ou zero para se abster. O limite é de uma inferência por comando, com 2048 tokens de contexto e até 96 tokens de saída.

A BrainNet verifica janela e pixels da região novamente. Apenas apontar solicita o cursor visual próprio pelo motor existente, sem clique, digitação ou movimento do mouse físico. Uma terceira leitura confere a estabilidade da região e o host informa a posição final. Uma animação ou o próprio cursor sobreposto pode impedir a confirmação. A estabilidade dos pixels não confirma a interpretação semântica. O modelo pode escolher um candidato errado. O comando não treina pesos nem arquiva quadros para treinamento.

Para testar, troque os lados das figuras e depois retire o círculo. Confira se o seletor acompanha a mudança e se abstém quando o alvo falta. Registre separadamente erros de extração, escolha e posicionamento. Use o teste de localização antes de apontar. Para desativar o seletor, remova BRAINNET_AIOS_MODEL e reinicie.

## Cursor próprio e demonstração de botões no Windows

Use a Conversa principal. A Visão ao vivo é somente leitura. Estes comandos usam o cursor próprio e a acessibilidade do Windows independentemente do modelo AIOS e do DeskDive.

- Experimente “mova o mouse em qualquer direção”, “faça um quadrado com o cursor”, “trace um retângulo com o cursor” e “trace um oito com o cursor”. No desktop e no navegador interno, o marcador mantém brilho total por 8 segundos, depois reduz o brilho por mais 12 segundos. O marcador não desenha no Paint.
- Para ensinar, deixe um botão inofensivo visível e envie `/mouse ensinar monitor 1`. Durante os 8 segundos seguintes, mova seu ponteiro até o controle e pressione um botão do mouse. **Seu clique continua valendo no aplicativo.** Prefira um botão que permaneça visível e não altere o título da janela. O primeiro pressionamento encerra a amostragem. Pressões muito curtas podem passar entre as amostras.
- `/mouse repetir` refaz apenas a última trajetória com o marcador. `/mouse repetir 2` escolhe a segunda. A origem é relativa ao centro atual do controle, o ritmo é o do marcador. A trajetória não é reproduzida se sair da tela. A identificação exige a mesma janela, processo, título, monitor e identidade acessível. Reiniciar o aplicativo de destino ou reconstruir o controle pode invalidar a demonstração.
- `/mouse clicar aprendido 2` prepara a ativação do botão da demonstração 2 se o pressionamento foi esquerdo. Sem número, usa a última. Os botões direito e central servem para demonstração de movimento.
- Para procurar pelo nome, deixe a janela externa no centro do monitor. Use `/mouse localizar monitor 1 botão Pincel` e substitua Pincel pelo nome acessível exato. `/mouse clicar monitor 1 botão Pincel` prepara uma ativação. A busca examina até 800 controles, exige um único botão correspondente e confirma o centro visível. Ícones sem nome podem ser ensinados por posição se o Windows fornecer identidade acessível.
- Confira aplicativo, botão e posição antes de enviar `/mouse confirmar CÓDIGO` na mesma conversa. O código de uso único vence em 30 segundos. Uma nova operação /mouse invalida a proposta anterior. Uma mudança de identidade ou retângulo depois da proposta bloqueia a ativação. O Windows precisa oferecer InvokePattern. Não há clique físico alternativo. A aceitação do pedido pelo Windows não comprova o efeito no aplicativo.
- `/mouse esquecer` limpa as demonstrações e a proposta da conversa. A memória fica em RAM, limitada a oito conversas com até oito exemplos cada, até reiniciar ou descartar exemplos antigos. Cada exemplo inclui até 120 posições relativas, botão pressionado e identificação local do aplicativo, janela (incluindo título) e controle. O gravador não salva telas, não coleta teclado e não treina pesos. As mensagens e respostas continuam sujeitas ao histórico normal do chat.

Os testes automatizados usam substitutos para Win32, UI Automation e temporizadores. No Windows, valide também um controle duplicado, uma janela sobreposta, uma mudança de alvo durante a confirmação e um botão sem suporte a ativação. Use uma ação reversível e confira o resultado na interface.

## Aprendizado automático integrado à visão

Na Visão ao vivo, **Aprendizado do mouse** começa em **Só na prévia**. Com uma conversa aberta e quadros recentes, mova o mouse até um botão acessível de uma janela externa e clique normalmente. Não é preciso usar o comando de ensino. Um clique real continua tendo efeito no aplicativo.

- **Só na prévia** acompanha o monitor da prévia enquanto ela recebe imagens, inclusive quando ela é iniciada pelo WAVES.
- **Prévia e fundo WAVES** mantém a prioridade da prévia. Ao fechá-la, a observação passa ao monitor do WAVES se a captura contínua estiver ativa. A opção não inicia uma captura.
- **Pausado** interrompe o aprendizado automático nos dois caminhos. A configuração vale para a execução atual. Para apagar as amostras da conversa sem voltar a aprender, pause e use `/mouse esquecer`.

O observador consulta a posição e os três botões do mouse em intervalos de aproximadamente 25 ms sobre o monitor escolhido. Não lê teclas. Exige deslocamento recente, um botão acessível elegível e um quadro posterior à pressão. Não memoriza telas. A comparação usa uma grade temporária de luminosidade de 32 × 18. Uma mudança perto do botão pode vir de animação ou de outra janela e não comprova sucesso do clique.

O painel mostra o número do último trajeto automático, amostras associadas e mudanças locais observadas. Trajetos semelhantes para o mesmo controle, monitor, janela, conversa e botão do mouse atualizam uma média de 32 posições relativas. Até oito exemplos compartilham a memória da conversa. A coleta automática não elimina exemplos manuais. A sessão mantém em RAM a identificação do botão, o título da janela e as trajetórias. O treinamento do aluno usa vetores de recortes revisados. Trajetórias e títulos não são entradas da rede.

Use `/mouse repetir 1` para mostrar a trajetória 1 com o cursor da BrainNet. A identificação do controle é revalidada. A coleta nunca aciona botões. Para uma demonstração automática, uma proposta de ativação exige o número explícito, como em `/mouse clicar aprendido 1`, seguido da confirmação de uso único. Se a interface foi reconstruída, a janela mudou ou o controle não é acessível, ensine novamente. Cliques muito rápidos, arrastos e mudanças rápidas de janela podem não gerar exemplos.

## Reconhecimento de símbolos e funções

Na Visão ao vivo, escolha **Reconhecer símbolos** com a prévia ligada. Para examinar uma barra de ferramentas pequena, selecione-a antes de usar o botão. Na Conversa, use “Teste de reconhecimento no monitor 1”. O teste é de leitura e não envia, exclui, abre links nem aciona os controles encontrados.

A análise visual compara contornos, disposição de pontos e traços com desenhos simples. A consulta de acessibilidade pergunta ao Windows pelos controles da janela sob o centro da área. O quadro e a consulta de acessibilidade podem corresponder a instantes diferentes. Ao encontrar um único controle conhecido na posição de um desenho, a resposta dá a função informada pelo Windows. As posições são relativas ao monitor, inclusive quando a análise usa um recorte. O relatório limita a saída a 12 hipóteses visuais e 16 controles adicionais. Um elo desenhado pode representar a ação de copiar ou inserir um link. Só a função de hiperlink identifica diretamente um link no relatório.

### Evidência e limitações

- O painel sintético de `PaintObservation.icon_panel` contém oito sinais em 853 × 480. O teste verificou os oito em fundo claro, cores invertidas e após redução para 512 × 288. A leitura do chat também foi exercitada em JPEG.
- Nos testes de desenho isolado em 24, 32 e 40 pixels, Adwaita e Breeze, o detector encontrou 6/6 menus de três barras, 9/9 grupos de três pontos e 6/6 lupas de busca. Identificou 3/6 ícones de zoom, 2/6 de exclusão e 3/6 de inserir link. Nos seis exemplos de envio de e-mail, houve duas setas e um envelope como pistas visuais. O desenho sozinho não confirmou a função de envio. Os temas foram usados para ajustar regras em 24 e 40 pixels. Esses resultados não medem a precisão geral no Windows.
- Para reproduzir a avaliação de temas, renderize em fundo branco os SVG simbólicos de ações do Adwaita (open-menu, view-more, view-more-horizontal, system-search, zoom-in, edit-delete, mail-send, insert-link) e do Breeze actions/22 (application-menu, overflow-menu, edit-find, zoom-in, edit-delete, mail-send, insert-link) em 128 pixels e reduza com Lanczos. Passe cada imagem a `symbol_candidates`. Os arquivos de terceiros não estão incluídos.
- O teste de acessibilidade usa dados simulados. Valide no Windows com uma lupa de busca, outra de zoom, um link e um botão de copiar link. Compare nomes e posições sem clicar. Ícones minúsculos, recortes sem contraste, componentes em tela desenhada e controles sem acessibilidade podem falhar.

## Aprendizagem de efeitos na visão ao vivo

Com observação de mouse habilitada, deixe o ponteiro sobre um botão de menu por cerca de um segundo e saia sem clicar. Retorne, aguarde a identificação e clique. Faça o mesmo com um botão que abre e focaliza uma pesquisa. Consulte `/mouse histórico`. Use `/mouse esquecer` para eliminar os exemplos da conversa. Por padrão, os dados de treinamento ficam em RAM. A persistência do aluno é opcional por conversa.

- A tabela usa os últimos 32 episódios da conversa. Distingue passagem, botões físicos e invocação por acessibilidade. Uma expansão exige transição de recolhido para expandido. Pesquisa exige novo foco em editor de busca na mesma janela. Sem evidência suficiente, o efeito fica desconhecido. “Sem mudança” se refere ao estado acompanhado durante a janela de medição.
- Mudanças de pixels, como um anúncio em movimento, não comprovam sucesso. Para treinar o aluno, o observador procura nos últimos 60 segundos uma passagem sem clique com estado estável, mesmo alvo e cena local semelhante. Se a mesma mudança ocorrer sem clique em um desses controles, a atribuição fica incerta. Isso reduz confusão e não prova causalidade. A H-MEM pode registrar um protótipo preliminar com efeito específico mesmo antes de existir um exemplo comparável.
- Para consultar o detector instalado, peça “Identifique os botões com OmniParser”. Só há detecção de regiões. Uma região única dentro de um botão acessível é candidata por até 20 segundos. A inclusão no treino exige o mesmo alvo, recorte compatível e efeito revisado. O aluno local usa projeção de 1024 componentes e 16 unidades ocultas. Começa a treinar após exemplos revisados das duas classes. Nenhuma hipótese autoriza cliques.
- Para testar a seleção de recursos, peça “Identifique os botões no modo adaptativo”. O sistema prioriza acessibilidade, histórico e reconhecimento local. A escolha entre memória e aluno considera tempo e acertos anteriores à atualização dos pesos. Exige seis revisões consecutivas corretas cobrindo as duas classes para confiar na rota. Uma abstenção interrompe a sequência. Um nome isolado lido por OCR não resolve um painel com vários ícones. Sem controle acessível, só dispensa a releitura por reconhecimento local em seleção pequena quando aluno e memória concordam. Se necessário, tenta OCR da região marcada e depois o detector local. Os pedidos explícitos de OmniParser e PaddleOCR mantêm prioridade.

### Validação e limites

Em BRAIN, execute `python -m unittest test_selected_vision.CursorLearning test_selected_vision.PaintObservation`. No ensaio sintético com seis imagens centrais de treino e 192 variações de deslocamento e contraste dos mesmos desenhos, o aluno acertou 96/96 menus e 96/96 lupas. A recuperação por protótipos isolada acertou 9 e 17, respectivamente, e se absteve nos demais. O ensaio não separa o ganho da centralização do ganho da rede. Em outro painel, o aluno reconheceu a lupa e as três barras arredondadas, com abstenção nos seis demais símbolos. A rota geométrica continua disponível.

No Dell, reserve aplicativos inteiros para avaliação. Compare a sequência fixa, o modo adaptativo e o detector explícito nos mesmos quadros, separando controles presentes e ausentes na UIA. Meça erros por função, abstenções, tarefas concluídas, chamadas pesadas e latência p95. Inclua mudanças espontâneas e ações que falham. Não considere ganho de eficiência quando a taxa de erro aumentar ou a conclusão de tarefas cair. A validação nativa, legendas neurais, previsão de navegação e a comparação da tabela com uma rede temporal permanecem pendentes.

### Ensaios adicionais do reconhecimento de menu e pesquisa

O aluno centraliza o contraste do desenho e normaliza a escala do aro da lupa. Marcas internas de zoom, linhas com marcadores e camadas inclinadas podem provocar abstenção. Os testes em `test_selected_vision.py` cobrem inversão de contraste, reamostragem, JPEG, casos ambíguos e desacordo entre fontes. O observador também procura efeitos transitórios com o ponteiro parado por até 1,5 segundo e descarta combinações de botões e trocas de janela durante a demonstração.

Medições locais em Linux, sem incluir os ícones de terceiros no repositório. Treino com os seis desenhos centrais do teste de translação. Renderização dos SVGs dos temas Adwaita e Breeze a 128 px e redução Lanczos em duas polaridades. Alvos Adwaita open-menu e system-search, Breeze application-menu e edit-find.

| Amostra | Menu | Pesquisa | Abstenções nos alvos |
| --- | --- | --- | --- |
| 16, 20, 24, 32, 40 e 48 px, usados no ajuste | 24/24 | 20/24 | 4 |
| 18, 22, 28, 36, 44 e 52 px, JPEG qualidade 70 | 24/24 | 24/24 | 0 |

São variações dos mesmos quatro arquivos. Os dois grupos não medem generalização para novas interfaces. Em 600 recortes dos demais símbolos do painel dos temas, o aluno se absteve em todos. Uma varredura exploratória adicional de 1.319 arquivos a 32 px ajudou a encontrar falsos menus. Sem rótulos funcionais revisados para esses arquivos, ela não mede acurácia.

Em cinco consultas ao mesmo quadro com respostas simuladas de acessibilidade (Menu, Pesquisar, Enviar, Excluir e nenhum controle), pedir explicitamente OmniParser chamou o adaptador cinco vezes. A rota adaptativa chamou uma vez, no caso sem controle. Os quatro nomes apareceram em ambas. A simulação mede a decisão de chamar o detector, sem medir velocidade ou sucesso no desktop.

## Mapa funcional e continuidade do aluno

Na Visão ao vivo, peça “Mapeie a interface”. Também é possível indicar o monitor ou marcar uma região antes da pergunta. A saída mostra contêiner, controle, função provável e centro relativo à área observada. O mapeamento depende de controles acessíveis. Ele usa até 192 elementos, 100 palavras com coordenadas e 16 recortes de botões. Se a estrutura acessível mudar durante o OCR, a leitura é descartada.

O grafo agrupa controles pelo menor contêiner registrado. Caixas com proprietários de mesmo tamanho geram aviso de ambiguidade. A associação de palavras exige registro comum, um único controle envolvente e uma linha de texto sem sobreposição. O mapa expõe funções do vocabulário fechado e sinaliza conflitos. A janela de conversa não recebe uma transcrição integral do OCR por esse comando.

- “Plano visual para pesquisar” dá preferência a um campo disponível. Se houver somente um botão, indica como verificar a abertura da pesquisa.
- “Plano para abrir o menu” requer um alvo único e habilitado.
- “Plano para enviar uma mensagem” procura um campo de mensagem com possibilidade de foco, sem indicação de somente leitura, e um botão de envio adjacente no mesmo contêiner. A proposta prevê confirmação humana e verificação da mensagem na conversa. A execução e a verificação automática de envio continuam fora dessa rota.

Esses planos são sugestões de leitura. Não geram tokens de ativação. Se o controle mudar de posição, a previsão pode acompanhar a translação por até 30 segundos com janela, identidade do controle, nome, tamanho e cena compatíveis. A autorização de clique mantém a validação exata. Duas medições consecutivas sem mudança passam a prevalecer na previsão. O histórico sinaliza divergências.

### Persistência local na Conversa principal

| Comando | Efeito |
| --- | --- |
| `/mouse persistir` | Salva o aluno atual e suas próximas atualizações revisadas apenas nesta conversa. |
| `/mouse temporário` | Remove a cópia persistente e continua com o estado em RAM. |
| `/mouse esquecer` | Remove também exemplos temporários, histórico motor e proposta pendente. |

A tabela ui_student_v1 na H-MEM armazena uma chave derivada do identificador da conversa, até 12 vetores binários por classe e os pesos da rede. Os vetores são derivados de imagens e devem ser protegidos como dados locais. A tabela não armazena imagens originais, textos, títulos, trajetórias ou permissões. O aluno distingue expansão de menu e foco em pesquisa. Ele pode se abster quando exemplos de classes diferentes são semelhantes. Ao reiniciar, o aluno pode sugerir uma função, mas a rota rápida precisa de novas verificações. Um registro inválido é ignorado. A exclusão é lógica no SQLite.

A suíte de testes verifica a restauração em processo Python separado, o isolamento entre conversas, o descarte após exclusão, OCR com coordenadas negativas do desktop e a rejeição de propostas ambíguas. A integração nativa com o Windows, programas reais e o tempo de resposta no Dell ainda precisam de medição.

### Ambiguidade, concorrência e custo do mapa

A leitura do conteúdo digitado em um campo não define a função dele. Para vincular um rótulo externo de pesquisa, o mapa exige uma palavra à esquerda com confiança de pelo menos 80%, alinhada a um único campo no mesmo contêiner e fora de outros controles. O plano recusa alvos sobrepostos, campos explicitamente sem foco e conflitos como lupa de zoom com nome de pesquisa. Um ícone sozinho não sustenta o plano de envio. A legenda de envio precisa corresponder à mensagem, excluindo outras funções como enviar um arquivo ou convite. Uma simples reordenação das linhas de acessibilidade preserva a observação.

Cada gravação do aluno troca a identificação da linha SQLite. Uma atualização automática só pode substituir a revisão que leu. Assim, a exclusão por outra instância invalida uma gravação pendente. Os testes cobrem duas conexões ao mesmo banco, inclusive exclusão seguida de nova ativação.

Em Linux, foram medidos 30 ciclos após aquecimento para cada tamanho de mapa. O ensaio chamou `describe_interface` em uma imagem branca de 853 × 480 com 16 colunas de botões simulados de 46 × 31 px, passos de 50 × 36 px, um botão Menu e os demais Salvar. Foram fornecidas até 99 palavras Salvar já localizadas. A biblioteca geométrica reutiliza apenas máscaras sintéticas imutáveis. As buscas por vizinhos são limitadas às funções que usam contexto. O tempo abaixo exclui captura, UIA, execução de OCR e apresentação da resposta.

| Controles | Mediana anterior em ms | Mediana atual em ms | p95 anterior em ms | p95 atual em ms |
| --- | ---: | ---: | ---: | ---: |
| 12 | 25,8 | 2,9 | 31,2 | 7,6 |
| 96 | 72,4 | 12,4 | 88,9 | 19,9 |
| 192 | 121,9 | 24,4 | 160,7 | 30,7 |

## Acompanhamento da interface e planos com confirmação

Na Conversa principal, com prévia ativa ou WAVES autorizado para observação do mouse, use `/mouse acompanhar`. Aguarde a primeira amostra e consulte `/mouse estado`. O pedido “Mapeie a interface” na prévia inteira também inclui um resumo temporal do mesmo monitor. Encerre com `/mouse parar acompanhamento`. O encerramento não desliga a prévia nem muda o modo de aprendizagem do mouse. Uma mudança de conversa, fonte ou monitor invalida a amostra. Reinicie o acompanhamento na nova sessão.

A observação usa a janela externa no centro do monitor. Um trabalho separado lê até 256 controles acessíveis e compara até 24 recortes de botões por amostra. A rotina espera 800 ms entre consultas e evita leituras repetidas por até 2,5 segundos quando a grade visual permanece igual. A amostra expira em 3,5 segundos ou antes, se a fonte perder validade. A frequência real depende do provedor. Movimentos rápidos podem escapar. Controles sem identidade acessível estável, duplicados, fora da tela ou protegidos são descartados. Acompanhar mudança de posição exige manter a identidade do controle na mesma janela. Alterações do título reiniciam a comparação.

A memória temporária conserva a identidade da janela, resumos visuais, posições e hipóteses. O acompanhamento não grava telas em disco. A previsão por aparência exige concordância entre o aluno e a semelhança com os protótipos hiperdimensionais dos exemplos revisados. Dois exemplos humanos recentes com o mesmo resultado podem informar uma previsão para o mesmo alvo e cena. Uma previsão nunca concede autorização.

### Experimento supervisionado

1. Use `/mouse planejar monitor 1 menu` ou `/mouse planejar monitor 1 pesquisa` com o aplicativo desejado no centro do monitor.
2. Confira o controle sugerido e a posição. É necessário um único botão acessível com nome compatível e estado verificável. Uma divergência entre função e previsão visual bloqueia a proposta. Se o estado já estiver satisfeito, não haverá proposta.
3. Só para executar a ativação, use `/mouse confirmar` seguido do código exibido em até 30 segundos. O código vale uma vez. O alvo volta a ser verificado antes da ativação.
4. Confira `/mouse histórico`. O verificador procura a transição de menu recolhido para expandido ou um novo foco no campo de pesquisa da mesma janela e monitor. Uma resposta positiva do provedor não basta. Se a comunicação cair, a rotina ainda pode verificar o efeito, sem ensinar o aluno com essa amostra.
5. Se o controle se deslocar ou o efeito permanecer incerto, a releitura pode sugerir nova localização ou revisão da região. Nenhuma segunda ação é disparada automaticamente. Uma mudança de janela pode impedir a releitura.

Essas duas rotas executam no máximo uma ativação confirmada. Não digitam termos nem enviam mensagens. Os testes desta etapa usam UIA e área de trabalho simuladas. Ainda é necessário medir o ciclo em aplicativos Windows reais.

## Assimilação OpenSkydive — primeiro recorte de contexto (revisão)

Fonte: [ThinkFlowLab/openSkydive, first_look.py, 9b5e30a](https://github.com/ThinkFlowLab/openSkydive/blob/9b5e30aafa44027b4010201576043b0fc7af1111/bridge/openskydive_bridge/first_look.py).
Licença Apache-2.0, cópia em `docs/third_party/licenses/OpenSkydive-APACHE-2.0.txt`.
Adaptação da seleção de aplicativo explicitamente nomeado: aqui é consultado o inventário
já observado pela BrainNet (nome de processo e metadados de produto), sem introduzir o
driver externo nem executar uma leitura, foco ou clique. Exige nome completo; não
herda o fallback por prefixo. Menções separadas ou duas janelas compatíveis não
permitem recorte. Nome não é autorização: `ground_plan` e o atuador existente continuam
responsáveis pelo contrato e verificação.

O consumidor é `CognitiveContext.planner_context`, incorporado ao prompt real do
planejador motor por `_execute_semantic_motor`. Com candidato único, reduz a lista
de aplicações e hipóteses de finalidade enviadas ao LLM; sem candidato, mantém
o contexto anterior. Não filtra o próprio pedido nem substitui histórico por
autoridade. Metadados da janela e textos da GUI não são publicados. Nenhuma nova
inferência, captura contínua, dependência ou memória paralela.

DeskDive continua sendo o adaptador de observação fixado em f785829 descrito acima;
o código nativo Rust e o driver OpenSkydive ainda não foram incorporados ao
repositório. Próximo passo: comparar as observações na mesma cena Paint, com
identidade de janela, monitor e escala física, antes de portar execução.
