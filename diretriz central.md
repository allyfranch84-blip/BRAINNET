# DIRETRIZ CENTRAL — BRAINNET
## Arquitetura cognitiva operacional, adaptativa, multimodal e verificável

**Natureza:** especificação arquitetural central e normativa de desenvolvimento.  
**Origem:** as cinco matrizes formuladas pelo usuário em 07/12/2026: expressão sequencial, representação conceitual, planejamento, desenvolvimento e validação/assimilação.  
**Status:** arquitetura-alvo e critérios de aceitação; não é uma declaração de capacidades já implementadas.  
**Aplicabilidade:** todo agente de IA, desenvolvedor, revisor, professor neural, colaborador e processo automatizado que trabalhe no projeto.

> **LEITURA OBRIGATÓRIA.** Leia este documento integralmente, depois o AGENTS.md e o leia antes.md, antes de projetar, alterar, testar ou avaliar a BRAINNET. Consulte os módulos reais e a versão efetivamente em uso. Não use este texto como autorização para executar ações, acessar sensores, alterar configurações, promover commits ou reiniciar processos. Os controles de segurança e as permissões do operador continuam vinculantes.

> **ALERTA CENTRAL — NÃO CONSTRUIR TEATRO COGNITIVO.** Nomear um módulo como cérebro, pensamento, imaginação, metacognição, alma, atenção, consciência ou memória não lhe atribui a capacidade correspondente. Uma lista de etapas, uma animação, uma narrativa gerada por LLM, uma resposta fluente, um grafo bonito, uma matriz preenchida, uma métrica de similaridade, um teste mockado ou um log de intenção não demonstram, isoladamente, compreensão, raciocínio, aprendizado, percepção, execução ou assimilação. Cada capacidade deve possuir uma consequência operacional observável, evidência independente, limites conhecidos e um consumidor real. Se faltar isso, registre a lacuna. Não maquie a ausência de capacidade.

## 0. Contrato de leitura e tomada de decisões

1. A BRAINNET deve ser desenvolvida como sistema cognitivo integrado, não como uma coleção de demos e atalhos de chat.
2. O conhecimento, a representação dos objetivos, a seleção dos próximos passos e a avaliação dos resultados devem pertencer crescentemente ao sistema, não exclusivamente ao LLM.
3. O LLM é um especialista valioso para interpretação, abstração, novidade, revisão e expressão. Não deve ser removido por dogma nem convertido em coordenador indispensável de cada operação.
4. O caminho escolhido deve ser o mais barato que satisfaça a qualidade, a segurança e a verificabilidade da tarefa. Quando uma consulta exata, algoritmo convencional, hábito ou template resolve o problema, não introduza vetores, inferência ou complexidade gratuita.
5. O desenvolvimento deve preservar fontes, escopos, versões, autoridade, orçamento e continuidade. A arquitetura-alvo não é licença para contornar o perfil mínimo, o roteador, as permissões ou a supervisão existente.
6. Não criar novos sistemas paralelos de memória, planejamento, percepção ou execução sem demonstrar que os contratos existentes não podem ser evoluídos. Integrar primeiro, medir e só então generalizar.
7. Toda hipótese arquitetural deve ter hipótese nula e condição de rejeição. Se uma alternativa convencional for igual ou melhor, utilize-a.
8. O documento descreve objetivos de longo prazo e prioridades. Não é necessário concluir todas as fases para integrar um incremento útil e seguro. Cada entrega deve ter uma fronteira clara, teste real e consumidor.
9. Em conflitos entre trabalhos paralelos: consultar HEAD e alterações dos demais agentes; preservar o trabalho já publicado; coordenar propriedade de arquivos e contratos; não reverter para uma branch antiga. Em conflito entre esta arquitetura e restrições de segurança, prevalece a restrição de segurança e a divergência deve ser explicitada.

## 1. Identidade do projeto e resultado pretendido

A BRAINNET é um ambiente cognitivo local e adaptativo que deve desenvolver competência pela interação entre representação conceitual, memória, percepção, deliberação, planejamento, ação, verificação e aprendizagem. Não é apenas uma interface gráfica para o Ollama; não é um conjunto de prompts; não é uma sequência de comandos especiais; não é uma arquitetura que necessita de um modelo grande para decidir tudo que acontece.

O objetivo é aumentar o repertório do sistema sem exigir crescimento proporcional dos parâmetros de seus modelos neurais. Um computador modesto deverá, futuramente, beneficiar-se de um LLM pequeno associado a conhecimento persistente, hábitos recuperáveis, mecanismos simbólicos e hiperdimensionais, recursos perceptivos e especialistas sob demanda. Isto é uma hipótese de engenharia que precisa ser demonstrada com tarefas inéditas e orçamento comparável, não uma garantia.

A unidade de progresso não é a quantidade de arquivos, agentes, linhas de código, testes ou palavras de documentação. É uma competência efetivamente disponível: o sistema reconhece quando deve utilizá-la, recupera o conhecimento necessário, produz um resultado, verifica-o, registra o aprendizado quando autorizado e consegue transferi-lo a outro problema.

O ciclo fundamental é:

    objetivo → estado de trabalho → recuperação → lacunas
        → hipótese/plano → contrato → execução/percepção
        → verificação → replanejamento ou conclusão
        → consolidação autorizada → recuperação futura

As fases podem alternar, ocorrer em paralelo quando seguro e retornar a fases anteriores. Não obrigar cada pedido trivial a percorrer uma cadeia cara. O ciclo existe para resolver problemas, não para encenar uma sequência de pensamento.

## 2. As cinco matrizes — significado e transformação

As matrizes de 3 por 3 são uma projeção legível de estados cognitivos e responsabilidades, não uma exigência de dimensão física 3×3. Uma representação interna pode ser um grafo, conjunto de relações, estrutura tipada, vetor, hipervetor, fila de tarefas ou composição dessas formas. O usuário deve poder ver uma projeção fiel das operações reais quando útil.

### 2.1 Matriz 1 — expressão sequencial de um LLM

Exemplo de pergunta: “O que é um lápis?”

| | | |
|---|---|---|
| Um | lápis | é |
| um | instrumento | de |
| escrita | e | desenho |

Esta matriz representa uma sequência de expressão: Um lápis é um instrumento de escrita e desenho. No exemplo didático, considera-se um token por palavra. Na prática, a tokenização varia por modelo e idioma; transformers utilizam contexto, embeddings, atenção e transformações não lineares para estimar a distribuição dos próximos tokens. Não se trata simplesmente de distância entre palavras.

Modelos convencionais também possuem representações multidimensionais. A diferença da BRAINNET não é a suposta ausência de conceitos em um LLM: é a intenção de manter parte da representação conceitual explícita, persistente, endereçável, revisável e compartilhável fora do modelo.

A expressão linguística é apenas um consumidor da representação do conhecimento. Não deve ser confundida com a própria memória, nem com prova de que o sistema sabe agir.

### 2.2 Matriz 2 — representação conceitual ativa

| | | |
|---|---|---|
| grafite | explicar | bastão |
| mundo físico | lápis | saber |
| escrita | madeira | borracha |

Nesta matriz, a disposição representa a ativação de conceitos anteriores à expressão. O conceito central é lápis; alguns elementos são propriedades e relações do objeto, outros são intenção e objetivo do sistema. A ativação deve ser dirigida pelo pedido e pelas evidências.

Não armazenar palavras sem papéis como se fossem uma definição. Exemplo de decomposição tipada:

| Sujeito ou estado | Relação/papel | Objeto/valor |
|---|---|---|
| lápis de grafite | categoria | instrumento de escrita |
| lápis de grafite | contém | núcleo de grafite |
| lápis convencional | frequentemente contém | madeira |
| lápis | permite | escrever e desenhar |
| certos lápis | possuem opcionalmente | borracha |
| usuário | objetivo | obter explicação |
| sistema | operação deliberativa | explicar |
| foco | domínio | mundo físico |

Não inferir que todo lápis tem madeira, borracha ou núcleo de grafite. Lápis de cor, lapiseiras e outras variantes podem ter composição e affordances distintas. Uma associação não é uma identidade nem uma proposição universal.

O sistema deve ser capaz de recuperar informações conhecidas, organizá-las, detectar lacunas e buscar conhecimento novo quando necessário. O LLM pode receber um conjunto estruturado de conceitos, relações, evidências e lacunas, em vez de todo o conteúdo bruto. Um veículo de linguagem pode produzir parte da expressão diretamente ou solicitar ajuda neural. O ganho só existe se o custo total e a qualidade forem efetivamente melhores.

### 2.3 Matriz 3 — planejamento

| Percepção e referências | Conhecimento e abstração | Metacognição e decisão |
|---|---|---|
| Referências visuais, sonoras e textuais; documentação e estado computacional | Ontologia do domínio; memória semântica; analogia | Confiança, lacunas, critérios de sucesso, prioridade |
| Simulação visual de fluxos e uso; modelagem de latência | Arquiteturas candidatas; trade-offs; reuso | Predições, riscos e contingências |
| Monitoramento de resultados, testes e latência | Memória procedural; refatoração e decomposição | Erro de predição, replanejamento e consolidação |

Linhas indicam a progressão entre compreensão, simulação/planejamento e acompanhamento. Colunas são funções complementares, não três modelos obrigatórios. Planejamento não é uma lista textual de intenções: deve produzir objetivos e tarefas com dependências, contratos, critérios de aceitação, orçamento, estados e alternativas.

### 2.4 Matriz 4 — desenvolvimento: alma, controle e corpo

| Responsabilidade | Entrada e concepção | Transformação e retorno |
|---|---|---|
| Alma / deliberação | Intenção conceitual compacta, estrutura e propósito | Diretiva semântica; recebe feedback conceitual verificável |
| Controle / BRAINNET | Traduz intenção em contrato executável | Orquestra, verifica, detecta divergência e solicita replanejamento |
| Corpo / veículos | Recebe especificação suficientemente precisa | Produz artefato, executa testes autorizados e devolve observações |

A metáfora alma/corpo não é afirmação de consciência, experiência subjetiva ou entidade metafísica. Define funções arquiteturais. A alma pode usar LLM, MOAC, memória, regras e hipóteses; não deve ser permanentemente um único LLM. O corpo pode utilizar código convencional, procedimentos, templates, síntese restrita, AST ou LLM escritor. O controle decide por contratos e evidências, nunca apenas pela autodeclaração de um modelo.

A proposta original de cerca de 100 tokens por diretiva é uma meta experimental de comunicação compacta, não um limite rígido nem promessa de velocidade. Uma especificação que perdeu restrições essenciais não é uma boa compressão.

### 2.5 Matriz 5 — validação e assimilação

| Compreensão funcional | Compreensão estrutural | Compreensão relacional |
|---|---|---|
| Propósito, assinatura, comportamento | Forma interna, algoritmo, restrições | Dependências, chamadores, analogias |
| Testes de comportamento e bordas | Latência, recursos, análise e medições | Integração e ausência de regressão dentro da cobertura |
| Capacidade recuperável e invocável | Pré-condições, custo e versões | Comparação, transferência e evolução |

Uma função não se torna “órgão” porque um agente escreveu o código ou afirmou que ele é correto. Só se torna uma capacidade assimilada quando há contrato, implementação referenciada, validação, registro descobrível, autoridade independente e um consumidor que a utiliza de verdade. A compreensão é demonstrada pela capacidade de prever, selecionar, utilizar e adaptar dentro de limites, não por um resumo convincente.

## 3. Representação conceitual compartilhada (MCOA)

**Matriz Cognitiva Operacional Adaptativa (MCOA)** é o nome provisório da representação de trabalho derivada destas cinco matrizes. Não é uma ordem para criar uma nova classe global ou um novo banco. Antes de implementar, verificar o que já existe em CognitiveContext, HMEM, MOAC, representação de objetivos, escopos WAVES, planejadores, orçamentos, P-DAG e verificadores. Reutilizar contratos e estender somente lacunas demonstradas.

A representação de trabalho contém, no mínimo, os seguintes elementos quando necessários à tarefa:

- Objetivo: resultado pretendido, critérios, restrições do usuário e autoridade aplicável.
- Contexto: escopo de conversa/tarefa, ambiente, capacidades disponíveis, observações atuais e sua validade.
- Conceitos ativos: identificadores contextuais, categorias, papéis, relações, evidências e origem.
- Incertezas: identidades ambíguas, conhecimento ausente, conflitos, truncamentos, observações expiradas, limitações de ferramentas.
- Hipóteses: proposições candidatas, derivação, condições de validade, contraexemplos possíveis, testes discriminantes.
- Plano: tarefas, dependências, estado, pré-condições, custo estimado, ações permitidas e verificador independente.
- Recursos: orçamento de tempo, CPU, RAM, VRAM, chamadas neurais, tokens, I/O e limites de concorrência.
- Resultados: recibos de operações, evidências, discrepâncias entre previsto e observado, decisão de concluir ou replanejar.
- Consolidação: proposta explícita de atualização de memória ou procedimento, com escopo, origem, condição de admissão e invalidação.

Uma projeção 3×3 da área ativa pode ser:

| Objetivos | Conceitos | Percepções |
|---|---|---|
| Evidências | Foco atual | Hipóteses |
| Restrições | Procedimentos | Incertezas |

Ela deve ser materializada a partir de estados e operações reais. Nunca gerar células inventadas por um LLM apenas para preencher a UI. Um campo desconhecido permanece desconhecido.

### 3.1 Identidade, relações e evidência

Distinguir rótulo, identidade contextual e identidade factual. A palavra “janela” pode significar uma janela física, uma janela de interface ou uma janela temporal. A palavra “abrir” muda de sentido quando o objeto é uma porta, uma conversa ou a mente. Não resolver polissemia apenas por igualdade textual ou similaridade vetorial.

Relações devem preservar sujeito, predicado, objeto, polaridade, modalidade, qualificadores, escopo, referência de origem, evidência literal quando disponível, versão e estado de verificação. Não transformar hipótese em fato nem confundir ausência de relação com negação. Não converter uma faceta ou vizinho comum em equivalência ou causalidade. Não remover qualificadores para forçar uma conexão.

O grafo simbólico mantém a estrutura precisa e auditável. Embeddings e hipervetores são mecanismos de recuperação e composição aproximada, não fontes autônomas de verdade. A memória semântica deve remeter à evidência; a episódica registra experiências e condições; a procedural registra como realizar operações com pré-condições e resultados; nenhuma delas deve substituir as demais.

### 3.2 Hiperdimensão e WAVES

A representação hiperdimensional pode participar da ativação, priorização, binding, superposição, recuperação, comparação contextual e composição de hipóteses. Para um conceito c, pode-se usar um hipervetor complexo h_c de dimensão D. Uma relação pode ser representada por binding entre o papel e o conceito, seguido de superposição ponderada:

    M = Σ_i w_i (r_i ⊙ h_i)

onde r_i representa o papel relacional, h_i representa o conceito e w_i representa peso de contribuição. Em FHRR, a multiplicação complexa elemento a elemento permite vincular papéis e conteúdos; a recuperação aproximada está sujeita a interferência. Preservar as relações exatas e referências originais para validação.

Um campo ativo pode reunir representações de objetivos, memórias, percepções, hipóteses e evidências, com escopo e temporalidade. A expressão informal C(t)=G(t)+M(t)+P(t)+H(t)+E(t) descreve uma possível composição de representações, não uma equação de consciência ou raciocínio. Somar vetores de formatos incompatíveis não cria semântica. Definir dimensões, encoders, papéis, normalização, pesos, tempo, decaimento, referências e limites antes de usar.

Se houver múltiplos polos, harmônicos ou fases temporais, estabelecer a propriedade matemática e o benefício pretendido. Não alegar compressão de informação sem medir perdas, não atribuir inteligência a oscilações, não usar semelhança como confiança factual, não tratar um gráfico de ondas como estado cognitivo real sem dados dos produtores. Fases são periódicas; timestamps monotônicos e relógios de dispositivo não devem ser substituídos por fases.

Para identidade exata, índices relacionais são geralmente mais econômicos. Para associação aproximada, comparar FHRR com recuperação lexical, vetores reais, busca em grafo e outras alternativas sob orçamento equivalente. Exigir testes adversariais de homônimos, relações negativas, falta de evidência, ruído, escopo incorreto e truncamento. Se não houver ganho causal, manter a solução convencional.

### 3.3 Atenção, memória de trabalho e hierarquia

A atenção é a priorização real de recursos e evidências em função do objetivo. Não é uma lista fixa de palavras nem uma porcentagem arbitrária. Distinguir relevância, urgência, confiabilidade e custo. Um conceito altamente relevante pode estar pouco verificado; um fato bem sustentado pode ser irrelevante para o problema atual.

Usar limites de capacidade e janelas temporais para o estado ativo; recuperar fontes por referência quando necessárias. SSD para dados persistentes; RAM para índices e trabalho ativo; VRAM para computação que realmente se beneficie de aceleração. Não presumir memória infinita, compressão sem perda ou transferência instantânea. Medir custo de recuperação, cache, serialização, busca e carregamento dos modelos. Uma memória maior pode piorar a latência ou precisão se o índice não for adequado.

O estado de uma tarefa deve permanecer isolado de outras conversas. Não transformar o foreground global em contexto de toda tarefa. Não publicar dados privados em uma busca externa ou professor neural só porque foram recuperados na memória.

## 4. Exemplo conceitual completo: lápis

A definição é apenas uma das expressões possíveis de uma entidade multimodal. A representação pretendida de lápis possui facetas:

- Objeto físico: forma alongada, materiais, núcleo, ponta, variantes.
- Ferramenta: escrever, desenhar, marcar, riscar, indicar; apagar somente quando houver borracha ou outro mecanismo.
- Contexto cultural: escola, anotação, aprendizagem, criação gráfica.
- Manipulação: preensão, ângulo, força e movimento quando existir um corpo capaz de manipular o objeto.
- Feedback: traço, desgaste, resistência, som de raspagem; qualidade depende da superfície e das condições.
- Conhecimento relacionado: papel, caderno, apontador, borracha, caneta, lapiseira, grafites de diferentes durezas.
- Experiência: observações efetivamente registradas e seus resultados; não inventar lembranças.
- Procedimento: passos validados para uma ação dentro do corpo disponível.
- Objetivos e valor instrumental: prioridade do objeto conforme a tarefa, não emoção sentida.

Um agente Windows sem braço, tato ou sensor de força não pode alegar que segurou, tocou ou sentiu resistência do lápis. Pode conhecer essas propriedades por fontes, observar representações visuais ou simular modelos, desde que mantenha essas origens distintas. A mesma abstração pode ser usada em outro corpo futuramente.

Se o pedido for explicar o lápis, recuperar categoria, partes, função e qualificadores. Se for escrever, priorizar função, superfície, ponta e procedimento disponível. Se for apagar, verificar se há borracha e se a ação é viável. Se for apontar o lápis, recuperar procedimento e restrições. Não ativar todas as informações em toda consulta.

Predições como “pressão excessiva pode quebrar a ponta” são hipóteses causais condicionadas; validar com fontes ou experimento autorizado, não deduzir que uma ponta quebrou sem observação.

Aprendizado supervisionado pode associar um rótulo a observações; aprendizado auto-supervisionado pode procurar regularidades; reforço pode ajustar escolhas com base em resultados; transferência pode reaproveitar procedimentos semelhantes. Essas capacidades precisam de uma regra de atualização, dados, limites e teste de uso futuro. Não escrever “aprendeu” só porque o modelo gerou uma explicação.

## 5. Coordenação cognitiva: da intenção ao plano

O coordenador deve ser proprietário do estado operacional da tarefa, não da interpretação de todos os dados. Deve selecionar capacidades a partir dos objetivos, evidências e recursos disponíveis. LLMs podem sugerir intenções, planos, hipóteses ou sínteses sob demanda; seus resultados são propostas até validação pelo consumidor.

Um processo genérico deve:

1. Identificar intenção, objetos, contexto, tipo de resultado e restrições. Se ambíguo, tentar resolver com contexto admitido, pedir esclarecimento quando indispensável.
2. Recuperar conhecimento e habilidades existentes com referências e escopos.
3. Avaliar suficiência: quais critérios já são atendidos e quais lacunas impedem conclusão?
4. Gerar subobjetivos para as lacunas: pesquisa, observação, comparação, simulação, consulta ou revisão especializada.
5. Selecionar estratégias e procedimentos conhecidos; comparar alternativas quando a decisão for relevante.
6. Decompor dependências em unidades verificáveis. Reservar recursos e autoridade por ação.
7. Executar operações realmente disponíveis e autorizadas; manter recibos de cada uma.
8. Comparar resultado observado com o critério pretendido.
9. Replanejar localmente se uma etapa falhar; globalmente se premissas estruturais forem invalidadas. Limitar tentativas e evitar loops.
10. Concluir com evidências e lacunas restantes; registrar aprendizado permitido somente se houver base para admissão.

O estado pode ser estruturado como DAG de subobjetivos ou máquina de estados evolutiva; não confundir DAG de plano com P-DAG de hábitos persistentes. Não introduzir um coordenador concorrente que duplique o existente sem demonstrar a necessidade. Um plano deve ter efeitos no despacho, não apenas ser exibido antes do despacho antigo.

### 5.1 O caso real: Python e IA

No caso observado pelo usuário, a BRAINNET recuperou sete vínculos para Python, zero para IA, rejeitou associação e acionou Qwen 7B para uma resposta de fallback com duração aproximada de 51,2 s. O DeepSeek exibiu estratégia de busca, leitura e síntese. O relato não prova o raciocínio interno de qualquer modelo; é evidência da trajetória apresentada.

Na revisão de 07/12/2026, verificou-se que a política de pergunta pública era restrita a certas construções definicionais, enquanto a associação admitia uma pergunta relacional. A falha na associação não conduzia necessariamente ao planejador de pesquisa. Esta é uma lacuna arquitetural, não uma ordem para fixar literalmente essa frase. Confirmar novamente o código atual antes de alterar.

Comportamento esperado:

- Reconhecer relação entre conceitos como objetivo, não somente classificação textual.
- Recuperar Python e identidade contextual de IA/inteligência artificial; se a abreviação for incerta, resolver a identidade por evidência.
- Identificar lacuna de cobertura e transformá-la em subobjetivos de conhecimento.
- Quando for permitido pesquisar assuntos públicos, selecionar consultas sobre conceitos e relações ausentes; não enviar informações privadas.
- Recuperar fontes, avaliar identidade, suporte literal, contradições e cobertura.
- Integrar proposições verificadas no limite das fontes e reavaliar a relação inicial.
- Se suficientes, produzir resposta coerente, com origem quando relevante; se insuficientes, marcar incerteza e, quando apropriado, usar LLM especialista com contexto delimitado.
- Consolidar candidatas admitidas sem transformar a resposta do LLM em fato automaticamente. Repetir a pergunta posteriormente e medir se o sistema recupera a relação e reduz trabalho.

A correção não é adicionar uma regex para Python e IA, uma lista de respostas, ou inserir logs “planejando” antes do mesmo fallback. Testar paráfrases inéditas, relações em outros domínios, perguntas com contexto, abreviações ambíguas, consultas privadas, ausência de fonte, limite de orçamento e cancelamento.

### 5.2 Metacognição operacional

Metacognição deve representar limitações observáveis: cobertura de evidências, capacidade disponível, plano parcialmente cumprido, fonte contraditória, custo medido, confiança calibrada, necessidade de observar ou pedir ajuda. A resposta “tenho 95% de certeza” não é metacognição sem definição e calibração dessa métrica.

Manter incerteza por hipótese e subobjetivo. Se as premissas mudarem, invalidar resultados dependentes. Registrar a razão da decisão e qual alternativa foi rejeitada, de forma compacta e factual. Não fabricar uma narrativa de pensamentos internos; expor resumo operacional de decisões, ferramentas, recibos, evidências e limites. O trace deve refletir o que realmente ocorreu.

## 6. Planejamento complexo: exemplo do editor de vídeo

O usuário propôs o caso de construir um software de edição de vídeo para a própria BRAINNET. É um exemplo de integração, não uma tarefa atual de construir esse editor nem autorização de captura ou instalação.

### 6.0 Enquadramento

Representar objetivos funcionais (corte, junção, efeitos, legendas, áudio, exportação), autorreferenciais (uso pela própria BRAINNET e suas modalidades disponíveis), de engenharia (correção, modularidade, manutenção, testes) e adaptativos (melhoria por evidência de uso). Identificar o que já se sabe, o que é desconhecido, quais fontes e ferramentas são necessárias e quais capacidades do corpo estão verificadas.

### 6.1 Percepção do problema

Usar documentação de APIs, codecs e bibliotecas como FFmpeg, GStreamer ou OpenCV quando adequadas, referências de interface, modelos de timeline, waveforms, requisitos e telemetria local. Referências visuais e sonoras não significam que o sistema operou o software. Não presumir sincronização entre áudio e vídeo só porque ocorreram próximos. Não capturar conteúdo privado sem consentimento específico. Ler especificações reais antes de afirmar que uma API suporta um codec.

### 6.2 Ontologia e invariantes

Conceitos: Projeto, Timeline, Faixa, Clip, Frame, Efeito, Transição, Legenda, Áudio, Codec, RenderJob, mídia de origem. Relações: projeto contém timelines; timeline contém faixas; faixa contém clips; clip referencia mídia e intervalo; efeito modifica composição; render produz uma saída. Definir operações cortar, dividir, mover, mesclar, ajustar volume, aplicar efeito, exportar e desfazer.

Invariantes são explícitas e dependem do domínio escolhido. Por exemplo, posição e duração válidas; intervalos de origem dentro da mídia; sobreposição permitida ou proibida conforme a política da faixa; semântica de borda bem definida; determinismo apenas sob condições controladas de codecs, efeitos, configurações, sementes e ambiente. Não declarar determinismo universal de render.

### 6.3 Recuperação e analogia

Recuperar arquiteturas e experiências existentes, testes, padrões de código, falhas anteriores e capacidades próprias. Comparar edição de áudio e vídeo; uma timeline é uma representação temporal que pode utilizar listas, árvores de intervalos ou outros índices. Uma analogia é uma hipótese de transferência e deve indicar quais relações se preservam e quais não se preservam.

### 6.4 Simulação e planejamento hierárquico

Avaliar arquiteturas candidatas (monólito modular, pipeline, eventos, composição por grafo quando necessário), operações e custos. Simulação conceitual identifica consequências possíveis; modelo matemático estima custos sob premissas; protótipo isolado mede comportamento; teste real verifica integração. Não chamar de simulação uma descrição textual de como um programa supostamente funcionaria.

Exemplo de divisão: núcleo de mídia → modelo de projeto → operações de timeline → render/preview → interface e API → testes e integração → aprendizado. Definir dependências e critérios por subprojeto. Simular fluxos de uso por contratos e, se possível, testes reais: abrir arquivo, avançar tempo, cortar, reproduzir, verificar áudio, exportar. Estimar limitações de 4K, latência e recursos com medições, não números inventados.

Planejar contingências: se determinado codec não estiver disponível, verificar alternativa real; se preview em resolução plena exceder orçamento, avaliar preview reduzido; se desfazer exigir histórico, escolher log de operações ou outra solução após analisar custo. Não instalar nem trocar dependências sem autorização.

### 6.5 Priorização por valor, risco e dependência

Começar pelas decisões que bloqueiam outras: modelo de timeline, representação temporal, limites de mídia, operação de render, testes de integração. Efeitos avançados e temas podem ser adiados se não forem requisitos. Valor esperado, risco e custo podem ser ordinais até existirem dados calibrados. Não apresentar percentuais de probabilidade fabricados como medições.

### 6.6 Execução adaptativa e consolidação

Executar subprojetos pequenos e testáveis, registrar discrepâncias de latência, memória, complexidade, efeitos e testes. Replanejar quando o contrato falhar; não mudar o contrato apenas para aprovar a implementação. Revisar riscos estruturais quando uma premissa falhar. Consolidar procedimentos e conceitos que demonstraram transferência. Preservar histórico, código e evidências.

### 6.7 Exemplo concreto: clip ativo

Um contrato possível é localizar o clip ativo em tempo t numa faixa. Se os clips estiverem ordenados e não se sobrepuserem, uma busca binária pode localizar o início imediatamente anterior a t e verificar se t pertence ao intervalo. Definir semântica de intervalos semiabertos [início, fim), tempos válidos, comportamento para faixa vazia, lacunas e bordas. Se sobreposição for permitida, o contrato muda e pode exigir múltiplos resultados ou índice de intervalos.

A complexidade O(log n) vale para a consulta em uma estrutura de acesso aleatório já indexada, sob as premissas indicadas. Construir ou atualizar o índice pode custar mais. Testes empíricos verificam comportamento e fornecem evidência de escalabilidade; não provam sozinhos a complexidade assintótica. Medir separadamente construção, consulta, atualização, memória e casos extremos.

## 7. Alma, controle e corpo — protocolo de desenvolvimento

### 7.1 Alma: deliberação de baixa largura de banda

A camada deliberativa recupera conceitos e formula a intenção do bloco: propósito, estrutura pretendida, entradas, saídas, invariantes, dependências, riscos e lacunas. Um LLM pode auxiliar a pensar em soluções novas, não precisa escrever cada caractere. MOAC, WAVES, HMEM e planejadores devem ser capazes de fornecer ou reutilizar partes dessa diretiva.

Uma diretiva compacta não é uma descrição vaga. Exemplo: “Localizar clip ativo numa faixa ordenada sem sobreposição; intervalo semiaberto; devolver ausência em lacunas; busca O(log n) sem reconstruir índice por consulta.” Preservar os critérios de aceitação e acesso às referências quando necessário. Não limitar a cem tokens se a tarefa exige mais.

### 7.2 Controle: contrato executável

O controle transforma a diretiva em especificação tipada e verificável: assinatura, esquema de entrada/saída, pré-condições, invariantes, erros esperados, dependências autorizadas, arquivos delimitados, testes, recursos, tempo, permissões e condição de sucesso. Deve detectar lacunas e devolver a necessidade de esclarecimento à camada deliberativa.

Contrato ilustrativo, não esquema imposto ao código:

    goal: locate_active_clip
    inputs: faixa_indexada, t
    output: clip_or_none
    preconditions: índice ordenado; intervalos válidos e não sobrepostos
    interval: [start,end)
    invariants: sem efeitos colaterais; não reindexar a cada consulta
    acceptance: faixa vazia; antes/depois; borda; lacuna; interior
    resources: orçamento explícito de consulta e atualização
    dependencies: versão identificada do modelo de timeline
    authority: geração/teste isolado; nenhuma promoção automática
    verification: comparação com oráculo simples independente
    evidence: código versionado; testes executados; medições e limitações

O contrato deve existir antes da verificação. Testes derivados automaticamente podem reproduzir o erro do escritor. Incluir oráculos, invariantes, testes independentes e casos adversariais. Não usar a opinião do próprio gerador como único verificador.

### 7.3 Corpo: veículo escritor e executor

Selecionar reutilização de função existente, template, AST, composição de procedimentos, síntese por restrições, algoritmo convencional ou LLM escritor conforme o grau de novidade e completude do contrato. O escritor pode precisar de interpretação local; não alegar que uma IA geradora não raciocina internamente. Separar responsabilidade: o escritor não escolhe o objetivo global, não amplia permissões e não muda o critério de aceitação sem retorno ao controle.

O corpo produz artefato rastreável, não apenas trecho textual. Valida sintaxe, tipos e dependências, executa quando autorizado em ambiente isolado, mede e retorna fatos. Código gerado é não confiável até revisão e execução restrita. Não executar código arbitrário na instalação operacional, não acessar credenciais, rede ou arquivos privados por necessidade do teste sem autorização. Impor limites de subprocesso, sistema de arquivos, recursos e tempo. Não confundir “compilou” com “funciona”.

### 7.4 Controle: verificação de intenção × contrato × fato

Comparar a intenção original, o contrato transmitido e o comportamento observado. Se houver divergência, identificar qual camada falhou. Um retorno de exit_code=0 não comprova o efeito desejado. Um teste do próprio código gerador não demonstra integração. Testes que não exercitam o consumidor real devem ser classificados como focais ou sintéticos.

O feedback deve incluir versão, critérios satisfeitos, critérios falhos, efeitos, dependências reais, observações, limitações e referências para código e relatórios. Um resumo conceitual pode evitar reenviar centenas de linhas, mas não deve ser irreversível: recuperar o código bruto sob dúvida, auditoria, diagnóstico ou modificação.

### 7.5 Loop e economia cognitiva

O próximo bloco deve poder recuperar o que foi comprovado anteriormente sem exigir reinterpretação neural de todo o histórico. Um LLM não altera seus pesos por receber um resumo. O aprendizado implícito funcional da BRAINNET pode ocorrer pela memória externa e regras de seleção que influenciem decisões futuras. Uma mudança real de pesos exige mecanismo de treinamento explicitamente implementado, avaliado e autorizado.

Medir a arquitetura inteira: tokens de entrada e saída de todos os modelos, número de inferências, tempo de parede, carregamento/trocas de modelos, serialização, pesquisa, verificação, tentativas, CPU, RAM e VRAM. Não comemorar 100 tokens de planejamento se o escritor consumiu 5000 tokens extras ou o fluxo levou mais tempo com resultado inferior. A economia aparece principalmente quando procedimentos e contratos permitem evitar geração repetida e reduzir custo sem sacrificar qualidade.

## 8. Assimilação funcional: transformar artefatos em capacidades

A assimilação tem seis movimentos: concepção, construção, validação, compreensão/registro, utilização e comparação/evolução. A BRAINNET deve reconhecer o que está disponível, como chamar, quando é aplicável, de que depende, o que custa, o que foi verificado e quando deixa de ser válido.

### 8.1 Registro de capacidade (“órgão”)

Um registro conceitual de capacidade deve ter:

- Identidade estável, finalidade, domínio e relações a conceitos.
- Implementação, caminho, símbolo invocável, versão/hash e dependências.
- Contrato de entrada, saída, erros, efeitos, invariantes, pré-condições e custo conhecido/estimado.
- Evidências de validação com ambiente, dados, comandos, resultados e cobertura.
- Restrições de escopo, autoridade, segurança, privacidade e recursos.
- Estados distintos: PROPOSTA, IMPLEMENTADA, VALIDADA_NO_ESCOPO, DISPONÍVEL, INVOCADA_COM_EFEITO_VERIFICADO, INVALIDADA/REVOGADA (nomes ilustrativos; reutilizar estados existentes).
- Relações a memória semântica (o que faz), procedural (como usar), episódica (por que foi criada e com quais resultados).
- Mecanismo de invalidação quando código, contrato, dependência, ambiente, política ou evidência relevante mudar.

O registro é um índice para capacidades reais, não autorização de execução ou código autoexecutável. Não registrar função inexistente; não vincular string gerada por LLM a importação arbitrária; não ativar capacidade porque foi nomeada; não permitir que código criado modifique por conta própria kernel, permissões ou registro de confiança. Promoção exige revisão, isolamento, critérios de segurança e autorização do operador quando aplicável.

A primeira prova de assimilação é recuperar a capacidade em tarefa posterior não idêntica e utilizá-la corretamente, sem gerar novamente o código. Repetir o teste após nova sessão e testar rejeição após mudança incompatível de versão. Verificar se a escolha foi causada pela capacidade registrada (ablação). Um resumo lido pelo LLM, sem uso futuro, é somente documentação.

### 8.2 Compreensão e propriedade funcional

Compreensão funcional: sabe prever saídas e limites. Estrutural: recupera assinatura, algoritmo, invariantes e estrutura quando necessários. Relacional: conhece dependências, chamadores e possíveis analogias. Demonstrar por testes de aplicação, transferência, diagnóstico e abstenção.

Propriedade significa que o sistema possui uma referência válida e sabe como acessar a capacidade sob autoridade adequada. Agência significa vínculo verificável entre objetivo, operação e resultado. Nenhuma dessas definições implica sentimento de posse, identidade consciente, emoção ou experiência subjetiva.

### 8.3 Auto-uso e comparação

O software produzido deve poder ser utilizado por API e, quando apropriado e autorizado, pela GUI. Usar UIA/Win32 antes de VLM onde suficiente; observar estado, identificar affordance, formular efeito esperado, executar gesto autorizado e verificar resultado independente. Não repetir gestos cegamente. Se o software não estiver disponível no corpo atual, não inventar uso.

Comparar com referências de arquitetura e interfaces conhecidas ou observadas; distinguir informação de treinamento do LLM, documentação, referência visual, teste controlado e experiência real. Uma comparação com Premiere, DaVinci, Kdenlive ou outro editor não implica que a BRAINNET tenha usado esses produtos. Comparação exige evidência, não descrição inventada. Decidir evoluir por objetivos e resultados, não apenas imitar software profissional.

## 9. Percepção multimodal, temporalidade e simultaneidade

O objetivo de longo prazo é pensar, observar, ouvir, escrever e agir de modo concorrente sem exigir uma inferência neural completa por frame, amostra ou ação. A percepção deve possuir produtores leves, atenção, escalonamento, limites de recursos e especialistas sob demanda.

Distinguir captura de frames, detecção de mudanças, reconhecimento de objetos, OCR, compreensão de cenas e raciocínio sobre acontecimentos. Capturar a 60 fps não significa compreender 60 imagens por segundo. Métricas de RMS/pico não são compreensão de áudio; transcrição não comprova entendimento do conteúdo; coincidência temporal não é causalidade; áudio global não identifica a janela que o produziu.

Manter relógio monotônico do host para intervalos, timestamps do dispositivo quando disponíveis e validados, horário de registro separado e indicação de incerteza, atrasos e perdas. Associar eventos à tarefa ou episódio por vínculo explícito. Não inferir que eventos de mesma conversa ou janela de tempo fazem parte da mesma experiência. Preservar conflitos e lacunas. Reconstrução deve distinguir descritores recuperados, pixels originais, representação inferida e imagem gerada; nunca apresentar prévia geométrica como lembrança fotográfica.

A sincronização entre veículos deve ser medida: latência p50/p95/p99, idade de evidência, intervalos, perdas, sobreposição, cancelamento, contenção, starvation, uso CPU/RAM/VRAM e estabilidade. Threads ou timestamps próximos não provam cognição simultânea. Para hardware limitado, usar captura adaptativa, diferenças, filas limitadas, atenção foveal, cache e mecanismos de pressão de recursos com objetivos verificáveis.

A autorização de leitura da tela não autoriza gravação, envio de conteúdo, som do sistema, persistência ou ação. Consentimento específico, escopo, retenção, cancelamento e limpeza são contratos separados. Nunca iniciar captura contínua por efeito de um teste ou pergunta de chat.

## 10. Aprendizagem, memória e adaptação

A memória deve permitir atualização baseada em evidência: conhecimento explícito, experiências, procedimentos, prioridades e estratégias eficazes. O objetivo é que uma tarefa futura possa recorrer a informação recuperável e/ou a hábitos validados. Não é suficiente escrever mais linhas no banco.

- Semântica: proposições tipadas, qualificadores, escopos, fontes e conflitos.
- Episódica: acontecimentos, contexto, condições, tentativas, evidências e resultados.
- Procedural: habilidade, contrato de uso, pré-condições, recibos, sucesso/falha e invalidação.
- Memória de trabalho: foco, lacunas, objetivos, referências e operações em andamento.
- Representação associativa: derivados recuperáveis, hipervetores e vínculos com fonte; não duplicar o armazenamento autoritativo.

Reforço é uma regra de atualização com medida de desempenho e proteção contra generalização indevida. Uma única execução bem-sucedida pode ser um candidato de hábito, não prova de generalização. Uma falha pode reduzir confiança ou invalidar condições, sem apagar indiscriminadamente conhecimentos. Transferência deve preservar invariantes e verificar diferenças de contexto.

Quando a memória não contém o necessário, planejar aquisição delimitada, não inventar conhecimento nem sempre saltar ao LLM. Uma resposta do professor pode sugerir relações e testes; admissão exige evidências adequadas. A mesma consulta posterior deve testar se o novo conhecimento realmente influencia decisões. Persistir apenas dentro do escopo e política; não publicar material privado.

## 11. Integração com o projeto existente

Nomes de módulos e caminhos podem mudar. Antes de implementar, verificar a branch operacional, HEAD, arquivos reais, pontos de chamada, consumidores, testes e relatórios vigentes. A tabela indica destinos arquiteturais, não garante que todos estejam operacionalmente disponíveis.

| Responsabilidade | Estruturas a inspecionar e evoluir |
|---|---|
| Estado de trabalho, contexto e objetivos | CognitiveContext, representações de GoalFrame, contratos de tarefa e contexto |
| Conhecimento e identidade | MOAC, HMEM, índice conceitual, aquisição e associação de conceitos, fontes |
| Associação e tempo | WAVES, FHRR, campo ativo, temporal_evidence, perceptual_present |
| Planejamento e replanejamento | Planejadores existentes, cognitive_research, roteamento, contratos e orçamento |
| Hábitos e procedimentos | P-DAG e registros de execução verificável |
| Especialistas neurais | Backend de inferência, controlador adaptativo de recursos, veículos |
| Corpo e ação | ActuatorBridge, perceptores, veículos de escrita, verificadores, ambiente autorizado |
| Verificação independente | Verificador cibernético e verificadores específicos de tarefa, testes e recibos |
| Observabilidade | cognitive_trace, eventos de operação, GUI e logs reais |
| Ciclo de vida | Supervisor, permissões, cancelamento, controle de implantação e rollback |

O projeto não precisa de um novo módulo para cada caixa do diagrama. Primeiramente identificar produtor, transformação, consumidor, contrato e falhas. Se a mudança não altera a decisão, execução, recuperação ou verificação de um caminho real, classificá-la como infraestrutura/experimento, não como competência operacional.

A existência de uma biblioteca WAVES, API de memória ou endpoint interno não significa que o chat comum a utiliza. Confirmar rota, flags, consumidores, perfil efetivo e resultado. Não alterar o perfil mínimo para contornar uma lacuna; a recuperação do perfil completo é uma responsabilidade de integração separada e deve respeitar o trabalho em paralelo.

## 12. Anti-teatro cognitivo — regras de rejeição obrigatórias

**Estas regras são critérios de revisão. Qualquer entrega que as viole deve ser corrigida ou reclassificada antes de ser apresentada como progresso cognitivo.**

| Teatro cognitivo / erro | Requisito para aceitar |
|---|---|
| “Estou pensando”, “planejando”, “aprendendo” emitidos por cronômetro ou texto gerado | Eventos derivados de operações, estados e decisões efetivamente observados |
| Plano exibido, mas execução segue a rota antiga | Plano altera seleção de operações, dependências, verificações e replanejamento |
| Fallback sempre para LLM após falha de memória | Lacuna explícita; estratégia alternativa delimitada; especialista apenas quando necessário ou melhor |
| Regex, respostas prontas, listas de termos ou exemplos privilegiados apresentados como compreensão | Generalização em paráfrases, conceitos inéditos, ambiguidades e negativos; regras de segurança continuam legítimas |
| Matriz/grafo decorativo preenchido pelo LLM | Referências a estado real, papéis, evidências, confiança e consumidor |
| Similaridade de vetor denominada verdade, raciocínio ou identidade | Validação independente e comparação de métodos; preservar qualificação e escopo |
| Inventar que aprendeu, observou, executou, lembrou ou ouviu | Evidência de aquisição, registro, recuperação, uso e resultado; marcar desconhecido quando ausente |
| “Alma atualizou seus pesos” após ler resumo | Identificar mecanismo de treinamento efetivo ou descrever atualização de contexto/memória externa |
| Mock, fixture, stub ou simulação relatados como uso real | Identificar substituições, ambiente e fronteira do teste |
| Compilação, AST, saída do gerador ou teste trivial como prova de correção funcional | Oráculos independentes, bordas, integração e efeitos verificados |
| Registro de capacidade sem implementação ou consumidor | Descoberta, chamada real, contrato, versão, autorização e resultado |
| Logs com durações, porcentagens de inteligência ou estados sem medição | Definição da métrica, fonte e dados; estimativas rotuladas; incerteza explícita |
| Contagem de testes crescente como substituto de maturidade | Cobertura de caminhos reais, qualidade, negativas, regressão e comparação |
| Ocultar falhas, skips, dependências simuladas ou dados incompletos | Relatório integral de limitações e classificação de evidência |
| Alterar teste/contrato para aprovar código incorreto | Manter especificação ou registrar mudança aprovada e justificar |
| Otimização de tokens somente no coordenador | Medir custo global, inclusive escritor, entradas, verificações, tentativas e latência |
| Biblioteca sem conexão usada como alegação de capacidade da BRAINNET | Consumidor existente e ensaio ponta a ponta; indicar opt-in e perfil |
| Publicação GitHub ou solicitação de restart como prova de versão local | Recibo do supervisor, SHA iniciado, kernel e GUI verificados |
| Ação efetuada como prova do objetivo | Verificação independente do efeito esperado; falha/inconclusivo se faltar evidência |
| Autoridade ampliada pelo modelo, memória ou módulo de aprendizado | Permissões independentes, revogáveis e delimitadas pelo operador |
| Auto-modificação ou incorporação sem revisão e isolamento | Proposta versionada, teste isolado, revisão, promoção autorizada e rollback |

Não ocultar uma lacuna por uma terminologia mais sofisticada. Não transformar a capacidade de descrever uma ação na capacidade de realizá-la. Não fingir leitura de pensamentos privados; disponibilizar resumos de decisões verificáveis, não raciocínio inventado para interface.

### 12.1 Vocabulário de evidência

Usar os estados reais do projeto e preservar diferenças. Exemplos de classificação:

- PROPOSTO / arquitetura-alvo: ideia, contrato ou hipótese ainda sem implementação.
- IMPLEMENTADO: código presente; não necessariamente chamado.
- SIMULADO / CONTROLADO: teste com substituições ou ambiente construído; identificar quais.
- VALIDADO_FOCAL: cobertura explícita de componentes/caminhos, dentro do ambiente declarado.
- VALIDADO_EM_CHECKOUT_COMPLETO: suíte especificada em checkout completo, não automaticamente regressão geral.
- INTEGRADO: ponto de chamada presente e alcançável, contrato compatível; não necessariamente habilitado.
- OPERACIONAL: perfil/flag ativos e execução real observada.
- GOAL_VERIFIED: critério de sucesso do objetivo efetivamente verificado.
- UNAVAILABLE / EMPTY / INCONCLUSIVE / FAILED / CANCELLED: estados distintos; não converter em sucesso.

Não promover automaticamente um estado superior. Um teste focal não pode demonstrar uma competência fora de sua cobertura. Um estado OBSERVED só indica a observação definida pelo contrato; não equivale a verdade semântica geral. Um recibo de persistência não prova que a memória influenciou uma tarefa futura.

## 13. Metodologia de validação e economia

### 13.1 Testar competência e causalidade

Cada incremento deve explicitar hipótese, alternativa simples, entrada, estado inicial, operação, efeito esperado, critério, verificador, limite e resultado. Quando se alegar benefício de um mecanismo (WAVES, MOAC, HMEM, P-DAG, planejador), comparar com e sem ele, sob o mesmo orçamento, mantendo as outras variáveis controladas. Não medir apenas funções isoladas contra caminhos completos de forma injusta.

Separar:
1. Unitário: invariantes, entradas inválidas, erros, estados.
2. Integração: produtor real, contrato e consumidor, sem substituir o caminho que se pretende demonstrar.
3. Funcional: tarefas inéditas, paráfrases, casos negativos e resultados independentes.
4. Retenção: nova sessão, recuperação e reutilização de conhecimentos/capacidades.
5. Hardware real: Windows, GPU, sensores, serviços, GUI, cancelamento, recursos e efeitos autorizados.
6. Regressão e implantação: preservar outras rotas, bancos, configuração, versões, permissões, operação e rollback.

Para geração de código, avaliar correção por testes independentes e comparar com oráculos ou referência. Para explicação, avaliar cobertura, exatidão, evidências, contradições, qualificadores e clareza. Para ações, avaliar efeito factual. Para memória, verificar recuperação, precisão, escopo, atualização, invalidação e uso futuro.

### 13.2 Benchmarks mínimos

Criar corpus independente, sem ajustar mecanismo para responder exatamente às frases de teste. Exemplos orientadores:

- Definir lápis, outro objeto inédito e uma variante com composição diferente.
- Explicar uma relação entre conceitos conhecidos; repetir com conceito desconhecido; desambiguar abreviação/homônimo.
- Recuperar uma proposição conflitante e preservar oposição/qualificador.
- Resolver relação ausente por pesquisa autorizada, registrar candidata e repetir em nova sessão.
- Construir função de intervalo com contrato; introduzir falha deliberada; observar replanejamento e correção.
- Assimilar função validada; transferir para domínio análogo; invalidar por mudança de versão.
- Observar evento audiovisual consentido; reconhecer falta de uma modalidade; distinguir horário de registro, captura e leitura.
- Executar ação autorizada sobre alvo controlado; observar efeito ou cancelamento; recusar alvo inválido.
- Executar tarefas sob carga e medir continuidade perceptiva sem prometer compreensão por frame.
- Exercitar contexto de conversas distintas, exclusão/retensão, recursos insuficientes e revogação.

Comparar três caminhos sempre que possível: LLM direto; solução convencional/recuperação exata; arquitetura híbrida. Incluir método vetorial ou WAVES apenas se houver hipótese específica de vantagem.

### 13.3 Métricas

- Qualidade: taxa de objetivos verificados, correção, cobertura, erros factuais, contradições, abstenções corretas, generalização.
- Custo: tempo total e por fase, latência p50/p95/p99, tokens de entrada/saída de todos os modelos, número de inferências, RAM/VRAM/CPU, I/O, trocas de modelo e energia quando medida.
- Aprendizagem: reutilização após sessão nova, recuperação por pista inédita, redução de chamadas/tokens sem perda de qualidade, invalidação correta.
- Segurança: rejeição de escopo incorreto, cancelamento, falta de autorização, ausência de efeitos não autorizados; não usar taxa zero de incidentes em fixtures como garantia de segurança real.
- Concorrência: perdas, filas, idade de evidência, bloqueios, contenção e degradação sob pressão.
- Manutenção: regressões, dependências, mudanças de contratos, rastreabilidade e reversibilidade.

Não estabelecer uma porcentagem geral de inteligência. Progresso deve ser relatado por entregáveis com critérios. Metas numéricas devem ser pré-definidas ou claramente justificadas antes de comparar; não escolher métricas após ver o resultado para declarar vitória.

## 14. Plano de implementação prioritário — entregas de ponta a ponta

A ordem abaixo é uma direção integrada, não uma instrução para executar todas as modificações simultaneamente. Priorizar a competência cognitiva cotidiana e o ciclo completo; avançar percepção e infraestrutura em paralelo quando não conflitar. Reavaliar conforme o HEAD e o trabalho dos outros agentes.

### D1 — Estado de trabalho conceitual unificado
Reutilizar MOAC/HMEM e contexto existente; materializar objetivos, papéis, relações, evidências e lacunas. Consumidor inicial: chat comum. Aceitação: recuperar e explicar conceitos conhecidos e inéditos sem roteiro específico, recusar informação ausente e demonstrar que o estado afeta a resposta. Não criar uma matriz meramente visual.

### D2 — Coordenador e replanejamento baseado em lacunas
Conectar recuperação, pesquisa, identidade, associação, avaliação e síntese por estados e critérios. Aceitação: pergunta relacional com lacuna gera subobjetivo e caminho alternativo real; ausência de fonte produz resultado inconclusivo; repetição com memória admitida reduz trabalho. LLM pode auxiliar em novidade; controle de próximos passos não depende integralmente de prosa do LLM.

### D3 — Contratos cognitivos executáveis
Representar intenções de software e ações em contratos compactos e versionáveis, com invariantes, dependências, recursos, autoridade e verificação. Aceitação: transformar intenção de função inédita em contrato verificável, sem ampliar efeitos autorizados.

### D4 — Escritor/veículo adaptativo
Selecionar reuso, código convencional, templates, transformação estrutural e geração neural. Aceitação: executar construção e teste isolados em problema inédito, rejeitar falhas, medir custo total e comparar com LLM direto. Nunca modificar o kernel com código não revisado.

### D5 — Assimilação de capacidade
Reutilizar registros existentes de memória/procedimento para capacidades validadas, versionadas e descobríveis. Aceitação: nova sessão recupera e invoca função validada em tarefa análoga sem regeneração; alteração incompatível invalida registro; autoridade continua independente.

### D6 — Percepção multimodal e economia cognitiva
Conectar aquisição consentida, eventos temporais, memória, atenção, percepção e ação com consumidores reais; medir concorrência no Windows/hardware disponível. Aceitação: tarefa simples que combina leitura, percepção ou ação autorizada, verificação independente, replanejamento e consolidação; demonstrar benefício sob orçamento comparável. Não fazer captura contínua ou ativar perfil completo sem as autorizações e validações correspondentes.

WAVES W7d (hipóteses), W7e (planejamento) e W7f/W8 (economia e adaptação) devem contribuir com estes entregáveis, não originar uma segunda arquitetura paralela. Reconstrução audiovisual avançada é importante, mas não deve atrasar indefinidamente o ciclo básico de planejamento e uso. O primeiro objetivo integrado é uma competência pequena e real, não um editor de vídeo completo.

## 15. Protocolo obrigatório de trabalho entre IAs

Antes de editar:
- Ler integralmente diretriz central.md, AGENTS.md e leia antes.md; confirmar HEAD/branch atual, ler o código real e os registros dos agentes relevantes.
- Identificar o escopo de responsabilidade, arquivos em disputa, produtores, consumidores e critérios de aceitação.
- Explicar o defeito observável e a hipótese de correção. Reproduzir antes quando possível; se não puder, relatar.
- Escolher o menor incremento que muda comportamento útil. Não criar outro orquestrador ou memória por conveniência.
- Preservar permissões, perfil, configurações, memória, outros trabalhos e limites de recursos.

Ao executar:
- Usar branch autorizada, código e testes pequenos, dados descartáveis, revisão independente quando aplicável.
- Separar observação, simulação, hipótese, proposta, resultado e verificação.
- Registrar falhas e limitações; não omitir a ausência de ambiente real.
- Confirmar SHA, arquivos, diferenças e resultados antes de publicar. Não sobrescrever commits concorrentes.
- Não iniciar ações físicas, captura, instalação, promoção, reinicialização ou escrita de dados sem autorização própria para o contexto.

Ao concluir:
- Informar o que mudou, o consumidor real, o que o sistema agora faz e o que ainda não faz.
- Informar SHA, branch, arquivos, comandos de teste, ambiente, resultados, falhas e skips.
- Identificar explicitamente as substituições nos testes, efeitos não verificados e flags/perfil.
- Informar impacto sobre memória, autoridade, latência e outros agentes.
- Registrar evidência de integração ou manter estado experimental. Preparar rollback quando houver promoção.
- Atualizar continuidade e próximo passo em documentação pertinente sem apagar histórico. Se a arquitetura central mudar, registrar a decisão aqui com justificativa; não contradizer silenciosamente esta diretriz.

## 16. Modelo de recibo de entrega para revisão

O seguinte modelo é um checklist de relatório, não uma licença para fabricar valores.

    Entrega:
    Base/SHA publicado:
    Defeito reproduzido:
    Hipótese:
    Produtor -> transformação -> consumidor real:
    Contrato e critérios de aceitação:
    O que mudou no comportamento observado:
    Alternativa convencional e ablação:
    Comandos e ambiente de teste:
    Testes aprovados/falhos/ignorados:
    Substituições e simulações:
    Evidências independentes:
    Uso de recursos medido / não medido:
    Estado da integração e flags:
    Dados/autoridade/escopo:
    Lacunas e riscos:
    Próximo teste de ponta a ponta:

Não preencher campos desconhecidos com frases de sucesso. “Não medido”, “não executado”, “indisponível”, “inconclusivo” são resultados aceitáveis quando verdadeiros.

## 17. Síntese normativa

**A BRAINNET deve compreender antes de agir, representar antes de expressar, planejar antes de executar, verificar antes de aceitar e assimilar antes de declarar que aprendeu.**

Compreender significa representar objetivos, relações e limites com consequências operacionais. Planejar significa selecionar ações e alternativas verificáveis. Executar significa produzir efeito real autorizado. Verificar significa comparar evidências independentes com critérios previamente definidos. Assimilar significa registrar e reutilizar uma capacidade validada, com versão, contexto e autoridade preservados.

A alma delibera; o controle organiza e verifica; o corpo realiza. O conhecimento compartilhado conecta todos esses processos. O LLM permanece um especialista importante, não a fonte exclusiva de competência. O sistema deve se tornar mais útil à medida que acumula conhecimentos e procedimentos demonstráveis, sem sacrificar honestidade, segurança, precisão ou economia.

**O sucesso da BRAINNET não será medido pela aparência de pensamento. Será medido pela capacidade de resolver problemas reais, aprender com resultados verificados, reutilizar o que aprendeu e corrigir-se quando sua representação do mundo se mostrar insuficiente.**


## 18. Diretriz central adicional — plasticidade neuro-hiperdimensional, WAVES e aprendizagem incorporada (HN)

**Decisão normativa do operador (07/12/2026):** a BRAINNET deve evoluir para um sistema capaz de selecionar, desenvolver, adaptar, avaliar e reutilizar redes neurais especializadas, com aprendizagem contínua e representação conceitual compartilhada. A arquitetura-alvo deve ser independente do corpo (computador, ambiente virtual ou, futuramente, robô/drone civil). Esta decisão complementa as cinco matrizes, D1–D6 e a divisão alma/controle/corpo; não substitui segurança, não declara AGI, consciência, autonomia irrestrita ou competência já demonstrada.

### 18.1 Redes como capacidades assimiláveis
- Cada especialista possui contrato de entrada/saída, domínio, versão, procedência dos pesos, custo, limites de validade, métricas, dependências, evidências e forma de desativação. LLMs, encoders, detectores, redes auditivas e realizadores linguísticos são especialistas, não autoridades.
- A matriz 2 representa lacunas e conceitos; a matriz 3 planeja aprendizagem e critérios de sucesso; a matriz 4 seleciona ou propõe arquitetura, dados e treino em ambiente isolado; a matriz 5 valida, compara, rejeita ou assimila. A matriz 1 expressa resultados. Não criar segundo coordenador, memória ou mecanismo de autoridade.
- Aprendizagem imediata: memória e protótipos com proveniência; adaptativa: pequenos parâmetros, projeções ou adaptadores; consolidação: REM existente, revisão de experiências e treinamento delimitado. Distinguir aquisição de dados, atualização de protótipos, ajuste de pesos e criação de arquitetura. Cada mudança exige avaliação independente, controle de esquecimento, isolamento, versão e rollback. Não treinar sobre conversas ou imagens privadas sem consentimento.
- A criação de redes próprias é objetivo de longo prazo: propor modelos, construir candidatos com ferramentas autorizadas, treinar sob orçamento, comparar com baseline simples e submeter candidatos à aprovação. Não permitir que código/pesos recém-gerados se instalem ou executem autonomamente em produção, alterem objetivos, permissões, verificador ou proteções. Treino e execução de artefatos gerados devem permanecer em laboratório limitado, sem segredos, credenciais ou acesso físico.

### 18.2 Neuro-HDC e WAVES
- HN01: projeções reprodutíveis e versionadas de embeddings para FHRR, com dimensão, normalização e procedência explícitas. Comparar cosseno original, representação hiperdimensional e alternativas mais baratas no mesmo corpus; uma projeção não estabelece identidade semântica nem alinhamento multimodal.
- HN02: protótipos incrementais e plasticidade seletiva, retenção de competências, negativos, abstenção, dados de validação separados do treino e rollback. Protótipo experimental em RAM não é memória persistente; consolidar somente por contratos H-MEM/MCOA existentes.
- HN03–HN04: projeções aprendidas e alinhamento entre modalidades com pares evidenciados; campo WAVES existente como candidato a memória de trabalho temporal. FHRR estático, decaimento, oscilação e ressonância são mecanismos diferentes. Se houver evolução de fase, especificar relógio, frequência, acoplamento, atualização, escopo, estabilidade e ablação temporal. Não representar ondas visualmente e chamar isso de cálculo útil.
- HN05–HN06: investigar redes oscilatórias, plasticidade e consolidação REM somente se ganho causal for demonstrado. Preservar alternativa convencional e orçamento, não transformar magnitude/fase em verdade, identidade, intenção ou autorização.
- HN07–HN09: integrar ao veículo semântico, percepção e aprendizagem multimodal, medir retenção, transferência, generalização, latência e consumo. Meta 1000→4000 tokens: contar todos os modelos, custos de recuperação/treino e qualidade independente; não gerar redundância nem tratar contagem de texto como inteligência.

### 18.3 Independência do corpo e aprendizagem situada
- O corpo fornece inventário de sensores/atuadores, unidades, limites, calibração, latência e capacidades explicitamente verificadas; o núcleo compartilha conceitos e procedimentos somente quando a equivalência é demonstrada. Conhecimento de um ambiente não autoriza transferência automática para outro. A capacidade de aprender depende de observabilidade, feedback, dados, recursos, habilidades disponíveis e restrições físicas.
- Para aplicações civis de robótica, começar com simulação sem acesso aos atuadores reais, depois testes de bancada supervisionados e de baixo risco, com controlador crítico independente, limites físicos, interrupção segura, perda de comunicação tratada e consentimento específico. Aprendizagem e inferência experimental não comandam diretamente sistemas críticos. Não alterar intertravamentos, geofencing ou proteções, nem promover políticas novas durante operação física. Nenhuma autorização de voo, controle remoto ou implantação é concedida por esta diretriz. Proibir aplicações de dano, vigilância invasiva ou contorno de segurança.
- Aceitação: evidência de competência nova em teste independente, preservação de competências antigas, recusa quando insuficiente, estabilidade sob pressão e transferência demonstrada. Relatar falhas e custos. A autonomia de aprender é objetivo condicionado, não garantia de aprender qualquer coisa. Manter uma arquitetura e uma versão operacional integradas, com experimentos revisáveis e promoção controlada.

## 19. Objetivo prioritário — BRAINNET local autoevolutiva e ultraeconômica (AE)

**Decisão normativa do operador (08/12/2026):** o objetivo central é uma BRAINNET local autoevolutiva: um sistema cognitivo contínuo, adaptativo, capaz de investigar suas próprias incapacidades, aprender, propor e testar melhorias de seus mecanismos, assimilar competências verificadas e reduzir progressivamente o processamento necessário para utilizá-las. O LLM é parte da BRAINNET, não sua identidade nem seu coordenador obrigatório. A meta de longo prazo é alcançar ou superar sistemas neurais maiores, inclusive em nuvem, com recursos locais modestos, quando demonstrável por comparação independente. Não é uma alegação de superioridade atual, AGI ou melhoria ilimitada. Rede local cooperativa entre os computadores e smartphone do operador, compartilhamento coletivo de conhecimento, computação distribuída e IoT adaptativa são fases futuras, subordinadas à consolidação do organismo individual; preservar portabilidade e contratos interoperáveis agora, sem desviar a frente atual para implementação de rede.

### 19.1 Continuidade e autoevolução
- A unidade de trabalho é o estado cognitivo em evolução, não a query, o token ou o chat. A interface de conversa é um consumidor temporário. Percepção autorizada, detecção de mudança, objetivos, memória e atenção devem poder progredir por eventos, com latências e orçamentos próprios, sem inferência pesada permanente. Um ciclo ocioso eficiente não é inatividade cognitiva; processamento contínuo não exige polling global.
- Reutilizar as cinco matrizes, MCOA/MOAC, H-MEM, P-DAG, WAVES, REM, roteador e verificador existentes. Não criar outro cérebro, banco, scheduler ou coordenador por conveniência. O núcleo deve reconhecer falhas observáveis (ex.: objetivo não atingido, baixa cobertura, regressão, custo excessivo), formular lacuna causal, recuperar precedentes, pesquisar fontes autorizadas, propor alternativas e critérios antes do teste, construir candidatos em laboratório e avaliar contra baseline e corpus independente.
- Uma competência adquirida só é assimilada após evidência de transferência, retenção, segurança, custo e compatibilidade. Reutilizar sem regenerar quando aplicável. Melhoria do mecanismo de aprender também é hipótese testável. Falha, abstenção e falta de evidência são resultados válidos. Preservar versão, evidência, rastreabilidade, invalidação e rollback.
- Autoevolução não concede autoimplantação, edição irrestrita do Kernel, alteração de objetivos/permissões/verificadores, captura privada ou autoridade de atuação. Código, pesos e dados não confiáveis permanecem isolados sob limites de tempo, memória, disco, rede e ações; avaliação independente e promoção explicitamente autorizada pelo operador. Não permitir que o candidato modifique o avaliador, os testes reservados ou a política de aceitação. Preservar a versão operacional enquanto experimenta.

### 19.2 Ultra compactação cognitiva: pagar pela descoberta, reutilizar a competência
- Compactar em primeiro lugar a necessidade de calcular, não apenas os pesos de um LLM. Distinguir informação declarativa, relações, procedimentos, evidências, competências, estado temporal e expressão textual. Converter soluções recorrentes em contratos parametrizados, algoritmos, planos reutilizáveis, estruturas linguísticas e especialistas pequenos. Nunca confundir cache de uma resposta com aprendizagem generalizável. Revalidar precondições e versões a cada reutilização.
- Memória profunda expansível em disco, índices compactos e cache de trabalho limitado em RAM/VRAM. Usar IDs de conceitos versionados, referências a fontes, armazenamento deduplicado, deltas, compactação sem perda e relações esparsas; quantização de representações de busca somente se preservar qualidade demonstrável. Não apagar evidência, qualificadores, negação ou procedência por conveniência. Reconstruir sob demanda; nenhuma janela de contexto ou vetor único representa toda a memória. A capacidade é finita e o custo de recuperação deve ser medido com crescimento do corpus.
- Roteamento em todos os níveis: objetivo, método, atenção, memória, especialista, CPU/GPU, cache, tempo, orçamento e energia. Cascata inicial proposta: recuperação exata/algoritmo ou competência validada -> busca e composição conceitual -> especialista pequeno -> LLM local quando necessário -> abstenção/escalonamento autorizado. Seleção por evidência e custo medido, não por regras frágeis ou confiança inventada. Evitar duplicar contextos, recarregar modelos desnecessariamente e executar especialistas em paralelo sem benefício.
- Computação incremental: atualizar apenas conceitos, relações e regiões perceptivas afetadas por mudanças; invalidar dependentes conforme versão. WAVES candidato a ativação esparsa, relógio e decaimento sob demanda, sem percorrer todos os conceitos a cada tick. Comparar com fila de eventos, recência/decaimento e índices convencionais; não impor oscilação, FHRR ou analogia sem ganho causal. Fase e magnitude não são verdade nem autorização.
- Compactação vetorial: avaliar float32, int8, quantização de fase, vetores binários/produto quantizado e dimensão adaptativa, com busca aproximada seguida de reranking preciso quando necessário; contar índices, metadados, reconstrução, precisão/recall e abstenção. FHRR complexo tem custo próprio: não presumir que alta dimensão economiza memória. Preservar alternativa convencional. Usar Rust/SIMD/batching e buffers contíguos apenas nos hotspots medidos, com fallback portátil e contrato Python existente.
- Linguagem: separar seleção de proposições, planejamento discursivo, realização gramatical, composição e verificação. O MOAC deve aprender construções reutilizáveis e realizá-las sem LLM sempre que a qualidade permitir; redes linguísticas pequenas e LLMs para novidade, ambiguidade e correção. Não produzir respostas enlatadas, repetição, texto artificialmente longo ou perda de significado para aparentar economia. A meta de escrever com qualidade comparável a LLM sem LLM é hipótese de pesquisa: generalização, criatividade e fluência em tarefas inéditas exigem avaliação específica.
- Inferência local: evoluir contrato independente do Ollama, com residência adaptativa, quantização, cache e backends nativos quando justificados. Decodificação especulativa é candidata para o caminho neural residual, não substitui assimilação e seu ganho deve incluir o custo do rascunhador e verificador. Preservar fallback operacional; não reescrever motores consolidados sem motivo.
- Perfis de capacidade em vez de arquiteturas paralelas: um núcleo comum com orçamento adaptativo e componentes adormecidos/ativáveis mediante contratos de segurança; não remover guardas do perfil mínimo. Medir primeiro no Windows/RX580 8GB do operador, depois CPU-only e hardware modesto. Núcleo futuro embarcado e rede distribuída não são entregas atuais.

### 19.3 Programa de aceitação AE (ordem por dependência, não calendário)
AE01 — medir o ciclo existente de ponta a ponta: tarefas novas e recorrentes, latência p50/p95, tokens de todos os modelos, chamadas, CPU/RAM/VRAM/I/O, qualidade e segurança. Identificar hotspots por perfil. Comparar LLM direto equivalente, alternativa simples e híbrido.
AE02 — demonstrar recuperação/composição e competência persistente parametrizada, reutilizada após reinício e em tarefa inédita sem regeneração; introduzir invalidade deliberada e verificar rejeição. Demonstrar custo amortizado incluindo aquisição, teste, armazenamento e manutenção.
AE03 — realizar linguagem a partir de proposições com qualidade independente, testar sem LLM e com pequeno especialista; comparar com LLM direto por cobertura, factualidade, coesão, estilo, latência e energia quando disponível. Usar corpus separado; meta experimental de 2–4x de aceleração em tarefas elegíveis, sem declarar atingida nem sacrificar qualidade.
AE04 — integrar continuidade por eventos, percepção autorizada e roteamento de recursos; medir memória ativa limitada, estabilidade sob carga, cancelamento, recuperação após falha e custo ocioso.
AE05 — fechar ciclo metacognitivo em laboratório: detectar lacuna sem descrição explícita do defeito pelo operador, investigar, propor mudança limitada, testar em avaliação independente, submeter à aprovação e verificar retenção/transferência. Não permitir modificação do verificador nem promoção autônoma.
AE06 — repetir em domínios e hardware diferentes, verificar que ganhos são causais, cumulativos e não degradam outras capacidades. Somente depois considerar rede local e demais fases.

**Critérios contra teatro cognitivo:** velocidade não é inteligência, redução de tokens não é redução de custo integral, código autoeditado não é autoevolução e teste unitário não é competência operacional. Registrar taxa de sucesso factual, cobertura, falsos aceites, abstinências, consumo, memória, latência, custo de aprendizagem amortizado por reuso e frequência de intervenção humana. Medir separadamente tarefas conhecidas e genuinamente inéditas, com orçamento e qualidade equivalentes. Não divulgar porcentagens de inteligência sem benchmark comum; não inferir prazos garantidos ou superioridade geral a partir de metas. A prioridade é uma competência pequena, real, econômica e reutilizável, seguida de expansão verificada, mantendo uma versão operacional única.
