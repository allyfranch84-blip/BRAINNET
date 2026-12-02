# BRAINNET — estado atual e continuidade arquitetural

Data: 02/12/2026. Branch: review/p59-cognitive1-reflection.
Base desta etapa: 851866d. Cursor geral: d24f915, 7dc7acb. Testes de contrato: 12b2c79.

## Identidade e finalidade

A referência central é **leia antes.md**, passos 1 e 2. BRAINNET é um sistema cognitivo comportamental, não um navegador, assistente conversacional ou conjunto de LLMs. Deve adquirir conceitos, prever efeitos, experimentar, verificar, corrigir e consolidar habilidades abstratas transferíveis entre ambientes. Windows, Chromium, Android, robôs e drones são corpos/ambientes, não a identidade cognitiva.

Hipótese de engenharia: inteligência pela qualidade das abstrações, com economia de energia, foco, atenção seletiva, baixo ruído e reutilização; não apenas mais tokens, parâmetros e contexto. Conhecimento acima da implementação. Memória reconstrutiva, consolidação, esquecimento seletivo e cognição distribuída são objetivos, não resultados demonstrados.

Cada instância deve operar sozinha e cooperar por rede quando disponível, compartilhando conceitos e procedimentos abstraídos, nunca senhas, tokens, cookies, biometria ou memórias privadas brutas. Distribuição de processamento, descoberta autônoma de hardware e continuidade de identidade precisam de implementação e validação integradas.

## Estado factual segundo histórico operacional informado pelo usuário

| Capacidade | Evidência / estado |
| --- | --- |
| Abrir Google e YouTube em aba interna | Solicitações emitidas; páginas visualmente abertas em testes anteriores. |
| Pesquisa contextual | Google funciona segundo histórico; YouTube recebeu navegação de pesquisa e campo preenchido, mas resultado final não confirmado em todos os testes. |
| Leitura perceptiva | DOM interpretado pelo modelo local nos exemplos de mouse, relógio solar e neuroplasticidade; integração geral DOM/OCR/UIA incompleta. |
| Atenção FHRR | Memória estrutural, predição de regiões e reobservação experimentais; generalização e redução de custo ainda não medidas em série. |
| Planejamento de navegação | Composição de aba e navegação; descoberta intermediária de sites; seleção autônoma de links e planejamento hierárquico geral pendentes. |
| Chat sobreposto | Usuário confirmou camada transparente; revisão posterior adicionou balões, posição inferior e compositor. Validação integral da última GUI não consta. |
| Cursor Chromium | Usuário confirmou deslocamento; histórico registra direita 21 pontos, círculo 58, quadrado 67, triângulo 66. |
| Clique e scroll Chromium | Eventos enviados; efeitos funcionais não verificados no histórico. |
| Cursor geral anterior | Falha: “mova o cursor 100 pixeis para baixo” deslocou ponteiro físico de (3206,770) para (3206,870). |
| Cursor geral nesta etapa | Marcador desktop nativo e roteamento independente implementados; aguardam Windows real. |
| Atuação externa independente | Incompleta: clique/scroll por controle nativo, movimento orientado a objetos externos, drag e teclado independente precisam de adaptadores e verificação. |
| Aprendizagem e autonomia | Consolidação P-DAG de habilidades motoras, reflexão autônoma, curiosidade contínua, REM/reconstrução de memórias e cooperação entre dispositivos continuam metas. |

## Contrato de agência motora

Uma identidade de cursor lógico da BRAINNET, posição no espaço do desktop quando observável, e projeções por ambiente. Chromium recebe coordenadas locais e acesso DOM/CDP quando apropriado. Windows usa uma janela nativa transparente à entrada, sem ativação, como representação visual do cursor. A trajetória considera os monitores reais; não usa a posição do ponteiro humano como origem. Comandos comuns em pixels usam coordenadas Win32 de tela; comandos explicitamente no navegador usam pixels CSS. A escala entre espaços usa limites observados da superfície nativa e dimensões DOM. DPI misto, transições de janela e composição real exigem testes.

Representação de cursor não equivale à entrega de input. O Windows convencional tem um ponteiro de sistema compartilhado. Ações independentes em outras aplicações devem selecionar meios apropriados: padrões UIA (Invoke/Scroll/Value), adaptadores específicos, automação com identidade de alvo, ou sessões virtuais isoladas quando necessário. Nunca mover o mouse humano e depois devolvê-lo como se isso fosse independência. O cursor visual próprio não constitui segundo dispositivo HID com eventos universalmente aceitos.

Ordens naturais de movimento reconhecidas não devem cair no motor físico. Planos semânticos compostos exclusivamente por movimentos relativos passam ao cursor próprio; planos com alvos ou eventos sem adaptador completo falham explicitamente, não são executados fisicamente. Rota experimental P4 física separada por comando explícito e controles de autorização existentes. Isso muda expectativas antigas dos testes físicos; outras rotas legadas ainda precisam de auditoria e regressão. Abertura de apps e rotas de percepção devem ser preservadas. O cache de planos semânticos motores requer nova integração com o cursor próprio.

## Próximas prioridades

1. Validar trajetória Win32 real, monitores com coordenadas negativas, DPI e independência do ponteiro humano.
2. Unificar seleção de adaptador por contexto efetivamente observado, não por nomes fixos.
3. Conectar UIA e outros adaptadores independentes ao cursor lógico: clique, scroll, drag, teclado; verificar execução/efeito/objetivo.
4. Generalizar alvo, ação e affordance, registrar erros e consolidar habilidades transferíveis no P-DAG.
5. Desenvolver curiosidade, previsão causal e memória reconstrutiva com limites de custo; descoberta de corpos e cooperação distribuída.

Não houve execução real de testes Windows ou build de GUI nesta revisão. Nenhuma mudança de frontend. Implementação publicada não equivale a confirmação operacional.
