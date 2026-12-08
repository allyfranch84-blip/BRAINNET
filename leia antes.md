# BRAINNET V8 — arquitetura integral, continuidade e desenvolvimento

> Documento de entrada do projeto. **Leitura obrigatória para qualquer IA ou colaborador: [diretriz central.md](diretriz%20central.md), integralmente, antes de propor, alterar, testar ou avaliar a BRAINNET.** Leia também AGENTS.md antes de alterar código. A diretriz central é a referência arquitetural para as cinco matrizes e contém critérios explícitos de rejeição de teatro cognitivo; não substitui os contratos de segurança.
> Esta edição é pública e deliberadamente não contém registros pessoais, credenciais, sessões de controle, conteúdo de conversas, dados de operação privados ou caminhos de backups privados.
> Referência técnica: P62.2, commit 044444b7da9005216b5355a16eb3f6bf56e9b9e4.
> A continuidade histórica integral permanece em arquivo local privado, conforme registro da P62.2; não foi reintroduzida no Git público.

> Diretriz adicional HN: a seção 18 de [diretriz central.md](diretriz%20central.md) estabelece aprendizagem neuro-hiperdimensional contínua, desenvolvimento supervisionado de redes próprias e adaptação a diferentes corpos, sem ampliar autoridade. Consulte-a em todas as entregas.

## 0. Como usar este documento

Este arquivo não é um changelog isolado. É a descrição de identidade, arquitetura, contratos, estado demonstrado, decisões históricas e próximos experimentos da BRAINNET.
Uma nova conversa de desenvolvimento deve compreender o projeto por inteiro antes de sugerir novos módulos.
O código e os recibos de execução são fontes de verdade sobre comportamento; a arquitetura-alvo não é uma afirmação de implementação.
Preservar as seções estruturais em revisões futuras. Atualizar o checkpoint e os capítulos afetados, sem substituir o documento inteiro por um resumo da última entrega.
Separar registros públicos técnicos de registros privados de operação. Uma sanitização não deve eliminar conceitos, contratos, falhas, metodologia e decisões arquiteturais.
Não inventar resultados de testes nem importar dados brutos de arquivos operacionais.

### 0.1 Fontes de verdade

- Repositório: allyfranch84-blip/BRAINNET.
- Branch de desenvolvimento: review/moac-integracao-cotidiana.
- main é preservada; não trabalhar nela sem autorização específica.
- A raiz operacional é a raiz versionada ativa; cópias históricas aninhadas não representam a mesma instalação.
- Kernel: BRAIN/BRAINNET.py.
- GUI: INTERFACE DE USUARIO/BRAINDET IU/project/src/components/MasterShell_(1).jsx.
- Diretriz arquitetural central e critérios de aceitação cognitiva: [diretriz central.md](diretriz%20central.md).
- Contratos de alteração: AGENTS.md.
- Supervisão: BRAIN/experimental_lifecycle.py, BRAIN/remote_supervisor.py, BRAIN/local_supervisor.py, BRAIN/control_dispatch.py.
- Memória: H-MEM e seu índice conceitual; experiências usam bancos descartáveis separados da operação.

### 0.2 Leitura inicial e checkpoint

1. Ler integralmente diretriz central.md, AGENTS.md e este documento; aplicar os critérios anti-teatro cognitivo a toda proposta e validação.
2. Confirmar branch, HEAD, raiz ativa, origem Git e árvore local limpa.
3. Consultar supervisor e comparar versão iniciada, versão do controlador, estado do Kernel e montagem da GUI.
4. Identificar permissões e tarefas ativas; não ultrapassar controles locais.
5. Ler os módulos diretamente envolvidos e reproduzir o primeiro defeito.
6. Preservar dados locais e separar testes simulados de observação real.
7. Aplicar incremento pequeno, verificar, publicar somente na branch autorizada e confirmar o efeito real.
8. Registrar resultados, limitações, regressões e próximo passo aqui, mantendo toda a arquitetura.

## 1. O que é a BRAINNET

### 1.1 Identidade do projeto

A BRAINNET pretende ser um ambiente cognitivo geral, adaptativo e local, e não apenas uma interface para conversar com modelos de linguagem.
Seu conhecimento deve existir em estruturas próprias, reutilizáveis por percepção, deliberação, expressão e ação.
Modelos neurais são ferramentas de interpretação, professores e especialistas de novidade; não devem constituir sozinhos a memória, a identidade ou a competência do sistema.
O objetivo de longo prazo é uma arquitetura capaz de observar um ambiente, formular hipóteses, aprender relações, planejar, agir, verificar efeitos e modificar estratégias.
A meta de autonomia não autoriza atuação ilimitada: objetivos, permissões, recursos e evidências delimitam a execução.

### 1.2 A metáfora da porta

Uma porta não é definida exclusivamente por sua imagem ou pela palavra porta. Pode ser compreendida como uma estrutura que separa espaços e modifica a possibilidade de passagem.
Uma interface digital, uma tampa, um portão ou um mecanismo desconhecido podem compartilhar relações abstratas sem possuir a mesma identidade ou função completa.
A BRAINNET deve distinguir a aparência observada, a organização espacial, o movimento, a consequência funcional e a hipótese de identidade.
A semelhança não prova função. Uma observação estática pode ser insuficiente; é preciso admitir incerteza, procurar evidência e testar hipóteses quando autorizado.
A mesma palavra pode significar fenômenos distintos: abrir uma porta e abrir a mente requerem conceitos, objetivos e métodos diferentes.

### 1.3 Corpo descoberto e conhecimento independente do hardware

O computador é um dos ambientes possíveis, não a definição do cérebro.
O corpo é a composição de sensores, atuadores, recursos, permissões e capacidades verificadas em um dispositivo.
Uma competência conceitual deve poder ser traduzida para métodos distintos em PC, celular ou outro equipamento, sem presumir que todos possuem as mesmas capacidades.
O sistema deve descobrir o que está disponível, adaptar seu plano e distinguir intenção impossível no corpo atual de incapacidade conceitual.
A distribuição entre nós e cérebros é direção futura, não competência geral demonstrada. Identidade, autorização, privacidade e continuidade devem permanecer explícitas.

### 1.4 Privacidade por construção

Conhecimento abstrato e competências transferíveis não são equivalentes a dados brutos de uma experiência.
Não compartilhar automaticamente imagens, conversas, arquivos, histórico pessoal, credenciais ou estado privado.
Um conceito pode ser compartilhável quando separado de sua origem sensível e validado; a transferência depende de autorização e política.
O armazenamento local de uma experiência não autoriza publicação, envio a professor ou promoção para conhecimento compartilhado.
As capacidades de supervisão existentes são delimitadas; não representam acesso arbitrário ao computador.

## 2. Arquitetura-alvo V8

### 2.1 Fluxo cognitivo

```mermaid
flowchart TD
  A[Ambiente e objetivo humano] --> B[Percepção multimodal e contexto]
  B --> C[Atenção e representações situadas]
  C --> D[Espaço conceitual compartilhado]
  D <--> E[H-MEM e índice conceitual]
  D <--> F[Hipóteses e deliberação seletiva]
  F --> G[Plano e competência]
  G <--> H[P-DAG e habilidades verificadas]
  G --> I[Veículos MOAC e atuadores]
  I --> J[Efeito no ambiente ou expressão]
  J --> K[Verificação e reflexão]
  K --> D
  K --> E
  L[Professores LLM VLM e ferramentas] <--> F
  M[Autoridade e orçamento] --> G
  M --> I
```

Este é o contrato arquitetural desejado. A integração de cada ligação precisa ser demonstrada separadamente.
O ciclo deve aceitar observação contínua, revisão de plano e trabalho concorrente sob controle de recursos, sem confundir um diagrama de arquitetura com implementação completa.

### 2.2 Camadas e responsabilidades

| Camada | Responsabilidade | Fundamentos existentes |
|---|---|---|
| Corpo e disponibilidade | Descobrir sensores, atuadores, janelas e capacidade | capability_lab, global_proprioception, app_identity |
| Percepção | Observar, extrair, separar sinal e ruído | perception_eye, vision_eye, audio_ear, visual_attention |
| Contexto situado | Resolver alvo, referência, estado da interface | cognitive_context, situated_web_intent, control_affordance |
| Representação | Identidades, relações, propriedades e estados | abstract_understanding, semantic_concepts, fundamental_concepts |
| Associação | Recuperar candidatos por similaridade e contexto | hyperdimensional, ghrr_core, ghrr_spatial, role_binding |
| Memória | Episódios, relações, esquemas e recuperação | hmem_engine, moac_conceptual_memory, memory_recall |
| Deliberação | Hipóteses, objetivos, plano e adaptação | cognitive_navigator, htn_planner, mission_manager |
| Competência | Trajetórias e habilidades verificadas | pdag_engine, causal_trajectory, skill_loader |
| Expressão | Linguagem, gráficos, código, interfaces | moac_vehicle, moac_visual_codec, visual_scene, editor_terminal |
| Execução | Métodos de ação e contratos de entrada | effector, actuator_bridge, browser_local_motor |
| Verificação | Resultado observado, efeito e objetivo | cybernetic_verifier, visual_goal_verifier, error_blackbox |
| Autorregulação | Orçamentos, foco e recursos | adaptive_resource_controller, model_residency_manager |
| Supervisão | Estado, avaliação e atualização limitada | local_supervisor, remote_supervisor, experimental_lifecycle |

A presença de um arquivo não comprova que está conectado ao caminho cotidiano. Auditar chamadas e estados de inicialização antes de atribuir competência ao Kernel ativo.

### 2.3 Representação compartilhada e tradutores bidirecionais

Um conceito deve manter identidade através de texto, imagem, som, geometria, ação e simulação.
Representações específicas de modalidades preservam evidências próprias, mas referenciam entidades e relações compartilhadas.
FHRR/HDC e GHRR são mecanismos de associação e representação; não substituem a identidade explícita, a geometria exata ou o teste factual.
Separar entidade, identidade, propriedade, parte, relação, papel, contexto, tempo, modalidade, origem e confiança.
Uma ligação aproximada recupera candidatos; a confirmação deve considerar estrutura e evidência.
A arquitetura deve suportar direção, incidência e composição de relações, não somente a presença de predicados.
Não confundir equivalência, analogia, correlação, implicação, causalidade e identidade.

## 3. Kernel, contexto e roteamento

### 3.1 Kernel

BRAINNET.py contém a integração da GUI, dos comandos, do navegador, da percepção e de rotas cognitivas. É um ponto de acoplamento relevante e deve ser alterado com cuidado.
O perfil experimental mínimo pode omitir serviços de cognição, memória e observação que existem no perfil completo.
Confirmar quais subsistemas são realmente inicializados; a mera importação de um módulo não equivale a funcionamento.
Preferir ativação sob demanda e interfaces pequenas, sem construir um segundo Kernel.
Manter rotas de conversa, interpretação situada, operações, artefatos visuais e ferramentas separadas por contrato, não por listas infinitas de frases.

### 3.2 Intenção, objetivo e contexto

O pedido humano deve ser interpretado à luz do ambiente e da conversa. Abrir, escrever, pesquisar, clicar e desenhar são objetivos que podem admitir métodos diferentes.
Distinguir verbo, entidade referenciada, capacidade, meio, condições, efeito esperado e critério de sucesso.
Não interpretar automaticamente nomes de páginas como aplicativos Windows.
Não confundir nome de ferramenta com objeto que ela manipula.
Objetivos compostos exigem continuidade: planejar etapas, observar o resultado de cada uma, recuperar de falhas e verificar o objetivo final.
Quando um referente é ambíguo ou uma ação não está autorizada, interromper ou solicitar esclarecimento específico, sem declarar que o objeto não existe.
Comandos diagnósticos não substituem a utilização automática pelo chat cotidiano.

## 4. Percepção multimodal e atenção

### 4.1 Olhos, ouvidos e sensores

perception_eye e adaptadores UIA/Win32 fornecem estrutura quando disponível.
vision_eye fornece caminhos de interpretação visual e OCR; visual_attention organiza atenção periférica e foveal.
audio_ear e speech_voice são fundamentos de entrada e saída sonora.
A preferência por UIA/DOM e sinais baratos antes do VLM é uma regra de economia, não uma proibição de visão neural.
A captura passiva pode detectar mudanças e selecionar regiões; inferência semântica completa é uma operação distinta.
Não presumir que 60 FPS de captura implica 60 FPS de compreensão. Medir aquisição, rastreamento, interpretação e deliberação separadamente.
O sistema deve reduzir carga em situações de uso intenso e restaurar capacidades quando necessário.

### 4.2 Percepção situada e contexto visual

Observar superfície ativa, janela, identidade, geometria, estado, geração, foco e coordenadas.
Associar evidências à situação que as produziu; revalidar antes de operar.
A informação disponível por UIA, DOM, OCR, pixels e sensores físicos tem limites distintos.
Amostra vazia, página inacessível, erro, conteúdo não observado e ausência factual são diferentes.
Rastrear regiões e objetos por posição, aparência e relações; não assumir identidade só por cor ou proximidade.
Separar observação de função presumida. Uma região conectada de mesma cor não é automaticamente um objeto físico.
A oclusão deve gerar incerteza sobre a continuidade, não apagar imediatamente uma identidade nem inventar o objeto oculto.

### 4.3 Percepção abstrata de interfaces

control_affordance, ui_ontology, ui_scene_graph e browser_context_read são fundamentos relevantes.
Campos devem ser tratados como objetos funcionais, usando papel, composição, vizinhança, contexto de conversa e controles associados.
Campos de pesquisa, mensagem, documento e formulário precisam de discriminação e hipóteses explícitas.
A interface pode ser um chat sem marca reconhecida e sem histórico de mensagens.
A classificação de uma interface não concede autoridade de clique, escrita ou envio.
A percepção funcional recente inclui testes simulados de campos inéditos, mas não comprova aprendizagem geral em páginas naturais.

## 5. Memória, conceito e aprendizagem

### 5.1 H-MEM

H-MEM é a memória híbrida existente. Armazena episódios identificáveis, contexto, payload e âncoras, e possui índice conceitual associado.
O índice de relações permite recuperação dirigida por papéis e escopos; não criar bancos de conhecimento concorrentes sem necessidade comprovada.
Episódios preservam a experiência; esquemas devem referenciar as fontes, sem confundir compactação com descarte.
Separar memória operacional de bancos de experimentação. Experimentos P62 utilizam hmem_test.db descartável.
Recuperação associativa e consulta por identidade exata são operações diferentes.
O novo identificador episódico inclui entropia de UUID, preservando o contrato numérico; a P62.2 reportou cem gravações concorrentes recuperadas sob relógio congelado.
Não modificar bancos existentes, promover fixtures ou executar reparos destrutivos sem revisão específica.

### 5.2 Memória Hierárquica Foveal Adaptativa (MFA)

Diretriz: atenção e memória devem se expandir ao redor do objetivo atual, com granularidade adaptativa.
O sistema não precisa manter todos os detalhes ativos simultaneamente. Recupera partes relevantes e aprofunda onde há incerteza.
Preservar a fonte exata quando necessária; o resumo é índice e não substituto obrigatório da experiência.
Uma associação recuperada pode orientar investigação; não é prova isolada.
Medir cobertura, latência, falsos positivos, custo de expansão e recuperação de detalhes esquecidos.

### 5.3 Memória Reconstrutiva Conceitual (MRC)

Diretriz: armazenar entidades, partes, relações, propriedades, eventos e evidências, para reconstruir expressões posteriormente.
A experiência episódica conserva detalhes particulares. A memória semântica conserva invariantes e conceitos. A memória procedural conserva métodos verificáveis.
Descrever ou desenhar o que foi visto é reconstrução episódica; criar uma nova variante é composição semântica.
Não preencher lacunas silenciosamente. Distinguir observado, lembrado, inferido, hipotético e imaginado.
P62 demonstrou reconstrução de contornos exatos em ambiente limitado. P62.2 adicionou uma reconstrução abstrata experimental. Nenhuma demonstra recuperação visual geral em ambientes naturais.

### 5.4 Representação hiperdimensional

hyperdimensional, ghrr_core, ghrr_spatial, qfhrr_core, role_binding, resonator_network e concept_alchemy são fundamentos e experimentos de associação.
FHRR pode representar vínculos papel-valor e favorecer recuperação aproximada. GHRR oferece estruturas de composição que precisam ser verificadas no uso efetivo.
A representação espacial fracionária é uma ferramenta para posições contínuas; não substitui geometria observada ou contexto temporal.
Hash lexical não equivale a semântica aprendida. Similaridade não implica causalidade ou sinonímia.
Preservar direção, participantes e tipos de relações. Separar recuperação aproximada de confirmação simbólica.
Avaliar colisões, sensibilidade a ruído, polissemia, ambiguidade e recuperação fora de distribuição.

### 5.5 Abstração, analogia e polissemia

abstract_understanding fornece contratos multimodais de observação, relação, proposta e verificação.
fundamental_concepts possui experimentos de formação de categoria, revisão de invariantes e continuidade.
Conceitos diferentes podem compartilhar subgrafos. Comparar a organização das relações, não apenas palavras ou predicados globais.
Uma palavra possui significados situados. A identidade semântica deve depender de contexto, papéis e evidência, não apenas normalização lexical.
Exemplo: abrir pode significar modificar uma barreira física, acessar um recurso digital, iniciar uma atividade ou mudar disposição mental.
Preservar hipóteses concorrentes. Uma associação deve ser reavaliada se surgirem contraexemplos.
Não promover declarações de um professor automaticamente a fatos.

### 5.6 Aprendizagem, curiosidade e consolidação

Professor LLM/VLM pode sugerir conceitos, relações, experiências e hipóteses; o sistema deve verificar e armazenar o que for apropriado.
cognitive_apprenticeship, professor_mode, moac_controlled_teachers e curiosity_engine são fundamentos relevantes, não prova de aprendizagem autônoma integral.
Uma falha deve produzir informação útil sobre objetivo, método, contexto, evidência ausente e alternativa.
A curiosidade deve ser limitada por objetivos, tempo, permissões, custo e política de fontes.
A consolidação de experiências e a reflexão offline são diretrizes associadas a memory_consolidator, rem_sleep_engine e outros experimentos.
Não transformar cada falha em uma regra rígida de frase. Procurar invariantes reutilizáveis.
Conhecimento de fontes públicas exige identidade do assunto, evidência, proveniência e tratamento de contradições.
Aprendizagem só deve ser declarada quando houver retenção, transferência e melhoria mensurável em casos inéditos.

## 6. P-DAG, ação e verificação causal

### 6.1 Competência e trajetória

P-DAG representa o caminho de habilidades e trajetórias verificadas, associado a causal_trajectory e adaptadores de execução.
Uma habilidade deve conter objetivo, precondições, estado observado, parâmetros, método, efeito esperado e evidência.
Não reduzir habilidade à repetição de coordenadas ou sequência de teclas.
A mesma intenção pode exigir ações diferentes conforme o corpo e o estado.
Uma competência transferida precisa de revalidação e pode falhar de maneira segura.
A existência de um motor de clique ou arrasto não prova que um objetivo composto pode ser alcançado.
Consolidação após UI-TARS, generalização e verificação completa continuam dependentes de integração e evidência.

### 6.2 Três níveis de verificação

1. Execução: houve despacho ou chamada efetiva?
2. Efeito: o estado esperado mudou de modo observável?
3. Objetivo: a intenção original foi satisfeita, independentemente do método escolhido?

Separar sucesso do transporte, sucesso do adaptador, efeito observado e objetivo confirmado.
Uma resposta textual afirmando execução não é evidência.
O resultado de um mock, simulação, cursor virtual, DOM, UIA ou ação física deve ter modalidade explícita.
cybernetic_verifier, visual_goal_verifier e error_blackbox são pontos de referência para contratos de verificação e diagnóstico.
Preservar evidência de falha; não desabilitar verificadores para passar testes.

### 6.3 Cursor próprio e motricidade

O cursor próprio representa presença e ação do agente sem equivaler a um segundo ponteiro físico do Windows.
A geometria dos monitores e o posicionamento do marcador podem ser observados separadamente do mouse humano.
O navegador interno possui métodos próprios para movimentos, formas, rolagem e interação situada; sua autoridade é delimitada.
Um marcador que se move não demonstra clique, foco ou edição bem-sucedida.
Ações físicas exigem autorização, revalidação da superfície e verificação factual.
O ensaio de cursor supervisionado de dezembro demonstrou deslocamento de 100 pixels no monitor experimental e objetivo verificado, sem entrada física. Esse resultado não prova motricidade geral.

## 7. MOAC — Modelo Operacional Adaptativo Conceitual

### 7.1 Pensamento não é texto

O MOAC é a direção arquitetural para que a BRAINNET opere sobre conhecimento, objetivos, relações e estruturas, em vez de depender exclusivamente da produção token a token.
O texto é uma das manifestações do pensamento. Imagens, código, diagramas, movimento e outras expressões devem referenciar o mesmo espaço conceitual.
O veículo cognitivo deve percorrer as estradas da memória, recuperar conhecimento apropriado, compor estruturas e realizar a expressão.
O professor pode ensinar ou corrigir, mas a competência adquirida deve permanecer fora do estado efêmero de um modelo.
Não usar a expressão semântica como desculpa para respostas prontas, repetitivas ou rígidas.

### 7.2 Veículos generalistas

| Veículo | Entrada conceitual | Saída |
|---|---|---|
| Linguagem | Objetivo, relações, fatos, discurso | Texto estruturado e coerente |
| Visual | Partes, geometria, relações e estilo | Desenho, cena, diagrama |
| Código | Intenção operacional, contratos e dependências | Código revisável e testável |
| Motor | Objetivo, estado e precondições | Ações e efeitos verificados |
| Perceptivo | Imagens, sinais e contexto | Hipóteses, observações e conceitos |

Os veículos devem compartilhar identidades e relações; não manter sistemas de significado isolados.
A via perceptiva e a via visual são direções complementares: imagem para conhecimento e conhecimento para imagem.
A via de código não deve executar automaticamente artefatos arbitrários. Separar expressão, revisão, autorização e execução.

### 7.3 Escrita procedural e planejamento discursivo

moac_vehicle, moac_discourse, moac_discourse_compact, moac_constructions e moac_taught_relations exploram planos e realização textual.
O objetivo é reduzir inferências e tokens sem degradar correção, completude, fluência ou organização.
Construções aprendidas podem organizar relações conhecidas, mas não substituem informação desconhecida.
Uma resposta curta em zero tokens não significa competência quando omite fatos ou produz linguagem mecânica.
Comparar baseline LLM direto, híbrido e memória automática, com prompts equivalentes, tempos completos e avaliador independente.
O custo do professor e a recuperação precisam entrar na medição.
Experimentos anteriores mostraram que certas rotas híbridas eram mais lentas ou verbosas, com aquisição real insuficiente; não declarar ganho geral sem novos resultados.

### 7.4 Documentos extensos e Espaço de Simulação Cognitiva (ESC)

Diretriz: escrever documentos longos por meio de modelo do assunto, objetivos, estrutura hierárquica, relações entre seções e recuperação focal, não apenas contexto textual acumulado.
Preservar dependências, referências, conceitos, decisões, consistência e revisão global.
ESC representa o espaço de hipóteses e simulação antes de agir; não confundir cenários imaginados com observações.
Planejar, simular, testar e revisar sob orçamento.
A meta de composição extensa e simultânea é prospectiva; medir trechos, coerência e custos antes de extrapolar para documentos enormes.

### 7.5 MOAC visual e bidirecionalidade

visual_scene, visual_composition, visual_layout, visual_representation e moac_visual_codec são fundamentos existentes.
Separar formato de saída, fidelidade semântica, geometria, validação estrutural e renderização real.
Um SVG, canvas ou diagrama válido pode representar o assunto errado.
O codec inicial utilizava vocabulário controlado de formas; P62 acrescentou contornos e relações espaciais, P62.2 acrescentou grafos, temporalidade e reconstrução abstrata.
A integração desejada é imagem para conceito, conceito para linguagem, conceito para desenho, linguagem para conceito para desenho e desenho para comparação com experiência.
Reconstrução a partir de contornos é diferente de composição semântica sem acesso a contornos.
O veículo deve evoluir para objetos hierárquicos, partes, relações e propriedades, sem regras específicas para cada classe de teste.

## 8. Economia cognitiva, concorrência e modelos

### 8.1 Metabolismo computacional

adaptive_resource_controller, adaptive_model_policy, inference_backend, inference_supervisor e model_residency_manager são fundamentos de orçamento e seleção de recursos.
Usar processamento barato e determinístico para tarefas bem conhecidas. Acionar professores maiores para novidade, ambiguidade e revisão.
Modelos locais e provedores são substituíveis; a arquitetura conceitual deve persistir independentemente.
Não exigir API paga externa para funções centrais.
Medir tempo de carregamento, fila, geração, recuperação, pós-processamento e consumo real.
Reduzir atividade de fundo sob carga intensa, sem prejudicar o uso humano do computador.
Não criar concorrência que sature RAM, VRAM, CPU ou comprometa um teste ativo.

### 8.2 Percepção e execução simultâneas

A arquitetura-alvo contempla aquisição visual contínua, atenção seletiva, escrita, deliberação e ação concorrentes.
Separar captura, rastreamento, observação semântica e ação. Nem todo quadro precisa de uma chamada ao VLM.
Compartilhar uma representação coerente de mundo com versões, contexto e evidência.
Evitar corrida entre comandos humanos e agente, mudança de alvo e atualização.
Orçamentos, cancelamento, isolamento e prioridades precisam abranger toda a tarefa.
A capacidade completa de observar, pensar, escrever e agir simultaneamente em tempo real permanece uma meta, não um resultado comprovado.

## 9. Navegador, interface e workspace

### 9.1 Navegador interno

embedded_browser e internal_browser sustentam a superfície nativa interna; browser_dom_adapter e browser_context_read fornecem observações.
A MasterShell apresenta o contexto e o backend revalida a aba nativa ativa.
A navegação depende de URL, geração, estado carregado, escopo e alvo.
browser_goal_planner e browser_goal_sequence tratam objetivos compostos, recuperação e continuidade.
browser_link_grounding trata links observados e critérios de elegibilidade; publicidade ou ação sensível requer tratamento contextual.
browser_composer_goal conecta sondagem, foco e escrita local verificada.
Ler o conteúdo de uma página não equivale a compreender sua finalidade nem a possuir permissão de agir.
Não interpretar uma aba inicial sem página nativa como página vazia.
DOM, OCR e percepção visual devem ser distinguidos. Não enviar conteúdo pessoal ou pixels pelo supervisor existente.

### 9.2 GUI e identidade visual

MasterShell é a interface real. Preservar a Home e seus componentes, transições, curvas, partículas, iluminação, hover, foco e geometria conforme AGENTS.md.
Organização de tabs, notas, mapa conceitual, chat, navegador, editor e logs deve ser compatível com a interface existente.
O workspace de conhecimento deve permitir navegar por conceitos e relações, indicando origem e estado de verificação.
Não apresentar mapas artificiais, dados mockados ou grades como conhecimento operacional real sem rotulagem.
Testes de build e montagem não demonstram fidelidade visual completa; verificar renderização e fluxo correspondente.

### 9.3 Editor e terminal

O editor deve resolver a raiz ativa de forma relocável, explorar arquivos de modo limitado, preservar rascunhos e separar referências de arquivos editáveis.
editor_terminal, native_editor_bridge, powershell_session e workspace_runtime são componentes pertinentes.
O terminal humano é uma ferramenta local; não equivale a shell arbitrário disponível para o modelo ou supervisor.
Separar edição, validação sintática, compilação, revisão, aprovação e execução.
Não expor configurações, credenciais, caches, modelos, logs pessoais ou arquivos fora do escopo.
A prévia de código e a inspeção estrutural são incrementos; não afirmar equivalência completa ao VS Code.

## 10. Supervisão direta, atualização e avaliação

### 10.1 Transporte e fronteira de autoridade

O supervisor local fornece operações limitadas e autenticadas. O canal remoto privado transporta solicitações e recibos.
Não publicar identificadores de sessão, credenciais, mensagens privadas ou detalhes operacionais de autenticação.
remote_supervisor, local_supervisor, control_dispatch, experimental_lifecycle, managed_services e git_startup_sync são referências.
Verificar privacidade do canal, permissões locais e escopo antes de qualquer efeito.
Correlacionar o recibo ao pedido, distinguir claim de recibo final, não repetir efeitos incertos.
O transporte não é um shell genérico e não possui, por si só, acesso a pixels, arquivos ou clique arbitrário.
O modo Chat–Chat é uma ponte explícita, não monitoramento indiscriminado de conversas.

### 10.2 Ciclo de atualização

Confirmar raiz, branch autorizada, origem, HEAD remoto, árvore limpa, ausência de divergência e tarefas em execução.
A atualização deve ser fast-forward e respeitar o consentimento local. Não forçar a main nem sobrescrever alterações não publicadas.
Distinguir controller_sha de launch_sha. Um Kernel atualizado pode coexistir com um controlador de revisão anterior.
Após atualizar, confirmar estado do Kernel, GUI, serviços, versão iniciada e efeito da alteração.
Não encerrar serviços de terceiros nem usar o launcher legado automaticamente.
Testes de documentos não exigem atuação física ou reinicialização por si mesmos.
Não declarar sincronização de uma revisão que ainda não possui recibo.

### 10.3 Percepção e diagnóstico remoto

observe_monitors fornece geometria limitada, não pixels.
observe_browser_structure consulta somente a aba interna carregada, usando sondagem funcional e revalidação; devolve categorias e evidências permitidas, não conteúdo bruto.
O primeiro ensaio dessa operação retornou indisponibilidade. A revisão diagnóstica posterior distinguiu NO_BROWSER_HOST após reinicialização.
A ausência do host não prova que a interface é vazia. O navegador é inicializado sob demanda.
runtime_selftest testa contratos com host simulado; PASS_SIMULATED não prova sucesso em navegador real.
O laboratório de avaliação remota admite perguntas sintéticas limitadas e rotas de interpretação, chat e MOAC. A resposta neural não é fato verificado nem ação executada.
A avaliação real de percepção exige autorização de uma cena experimental e evidência do canal utilizado.

### 10.4 Workflow de engenharia

```text
baseline -> hipótese -> alteração mínima -> teste focalizado -> regressão
        -> revisão -> publicação autorizada -> atualização -> recibo
        -> teste prático -> transferência inédita -> documentação -> novo ciclo
```

Codex e ChatGPT são professores e revisores. A BRAINNET deve adquirir competência própria, não depender indefinidamente do professor para realizar cada tarefa.
Não iniciar loops ilimitados, ações físicas ou capturas privadas sem autorização e mecanismos reais.
Cada ciclo precisa de critérios de parada por falha, regressão, segurança, indisponibilidade ou falta de progresso.
Preservar histórico técnico e registrar o que foi realmente demonstrado, inclusive falhas.

## 11. Evolução técnica e decisões históricas

Esta seção reconstitui o histórico arquitetural relevante em linguagem pública. Não é a transcrição integral de logs privados.

### 11.1 P59 / Cognitive.2.x — objetivos e percepção situada

- Desenvolvimento incremental de descoberta web e navegação por objetivos.
- Separação de identidade do aplicativo, nome da página e método de abertura.
- Continuidade de objetivo até a leitura, referência e foco no compositor.
- Discriminação de links, publicidade, ordinais, hipóteses e confirmação explícita.
- Cursor próprio, exploração espacial e distinção entre movimento virtual e efeito físico.
- Recuperação de obstáculos e diagnósticos de cancelamento; não encerrar objetivo por uma interpretação superficial.
- Orçamentos de tarefa e isolamento de conversa.
- Primeiras composições visuais, formas, gráficos, organização hierárquica e seleção de representação.
- Separação entre entendimento visual, compilação de forma e contrato de renderização.
- Regressões de expressão visual exigiram correção de roteamento, validação e fidelidade do assunto.

### 11.2 P60 — cena e expressão visual

Contratos de composição e desenho distinguem texto, diagrama, gráficos, geometria, roteamento e atuadores.
A validação do formato de cena não equivale à validação semântica de uma representação.
Uma solicitação de desenho não deve ser confundida automaticamente com pintura no desktop.
O caminho simples de forma pode ser procedural, sem inferência neural. A P62.2 ajustou testes P60 que não correspondiam aos contratos vigentes; não houve mudança de roteamento nessa correção.
A fidelidade do assunto e a generalização visual continuam critérios de avaliação separados.

### 11.3 P61 — abstração multimodal

Um conceito, múltiplas manifestações. Contratos independentes de modalidade para observações, relações, propostas e verificação.
Deliberação seletiva, professores e retenção adaptativa. Não duplicar H-MEM, P-DAG ou mecanismos de associação.
A promoção de uma proposta exige evidência de identidade e verificação apropriada.
Fundamentos de entidade, identidade e propriedade foram estudados e relacionados em laboratório; propostas ensinadas não são fatos gerais comprovados.
Avaliar retenção e transferência fora do corpus controlado.
Não promover unidades experimentais apenas porque os testes do laboratório passaram.

### 11.4 MOAC V1 a V3.4B — expressão e memória

V1: ensaios de veículo híbrido e planejamento compacto; separação entre elaboração de plano e realização.
V2: veículos generalistas e estrada mnemônica comum, tentativa de ativação automática no chat.
V3: representação bidirecional, primeira estrada persistente de abstrações, recuperação de conceitos e ensino.
V3.1: integração inicial e falhas de identidade e fallback.
V3.2: realização procedural concorrente à transmissão do professor, como experiência.
V3.3: recuperação conceitual no chat normal, proteção da identidade do assunto.
V3.4: construções aprendidas, expressão contínua e planos compactos.
Ensaios reais mostraram respostas de qualidade desigual, recuperação insuficiente e rotas híbridas por vezes mais lentas que LLM direto.
A prioridade continua sendo melhorar competência e economia em uso cotidiano, não fabricar sucesso a partir de comandos isolados.

### 11.5 Consolidação V8

Houve auditoria de memória, reparo de integração e reindexação, estudo de fontes e associações, mapas conceituais, retenção e recuperação.
Preservar fonte e identidade conceitual; impedir equivalência automática entre termos parecidos.
Mapas e esquemas devem representar unidades persistentes ou propostas com estado explícito.
A aquisição multifonte, a polissemia, analogias e vizinhança conceitual ainda exigem testes de transferência.
O perfil mínimo e a arquitetura completa precisam de integração seletiva; módulos existentes não são automaticamente ativos.
A estratégia é promover somente competências comprovadas, mantendo experiências isoladas.

### 11.6 Supervisão e workspace — evolução recente

Foram desenvolvidos supervisão local, transporte privado, atualização de branch, controle limitado do cursor próprio, laboratório de avaliação sintética e comunicação explícita Chat–Chat.
Evoluíram workspace, mapa conceitual, editor local, terminal humano e notas, com proteção da Home.
Foram adicionados testes de confirmação interativa, foco e escrita de campos funcionais, proteção contra mudança de alvo e transferência simulada.
A observação estrutural remota foi integrada e diagnosticada; a validação de uma interface real carregada ainda requer novo ensaio.
Não interpretar desenvolvimento de infraestrutura como aprendizagem autônoma.

## 12. P62 — percepção, memória e reconstrução visual

### 12.1 Primeiro incremento (8e997a0)

observe_scene segmenta regiões de cor em cenas controladas, extrai contornos, propriedades e relações 2D. Componentes são regiões, não identidade física persistente.
remember_scene grava o episódio em H-MEM experimental com âncoras e hipóteses de categoria; recall_scene reconstrói a imagem exclusivamente a partir do episódio.
O experimento admite canvas de até 262.144 pixels, fundo branco, paleta limitada, até 32 regiões e 2.048 vértices.
Quatro cenas controladas foram reconstruídas com igualdade RGB, imediatamente e em novo processo.
A validação WebView2 ocorreu em canvas experimental isolado, não na percepção geral do chat cotidiano.
O teste de transferência da categoria usou invariantes de predicados, sem estrutura de participantes.
Os tempos locais reportados de reconstrução e verificação foram 2,50–3,29 ms, sem tokens neurais nessa rota.
Essa evidência comprova reconstrução geométrica e persistência experimental; não comprova compreensão funcional geral.

### 12.2 P62.2 — representação relacional

scene_properties passou a preservar grafo relacional com entidades e direção; predicate_summary mantém o comportamento resumido para experiências anteriores.
match_structure realiza confirmação de encaixe simbólico injetivo sob orçamento; recuperação aproximada FHRR ordena candidatos.
Contato e separação são relações simétricas, enquanto ordem espacial possui direção.
A recuperação precisa preservar incidência: os mesmos tipos de predicados podem corresponder a grafos distintos.
Ausência de encaixe dentro do orçamento é inconclusiva, não prova de ausência.
Temporalidade reutiliza assess_continuity e previsão de centro; associação não certifica identidade.

### 12.3 P62.2 — temporalidade e recuperação

temporal_observation, teach_transition e transfer_transition exploram associação entre quadros e analogias de transições.
Quarenta sequências de três quadros foram avaliadas após correção de um defeito do gerador.
O conjunto deixou de ser estritamente cego e tornou-se exploratório.
Foram reportadas oito aberturas, 24 negativos, oito abstenções com incompletude sinalizada e 32 analogias recuperadas.
A rota utiliza conectividade espacial já medida, portanto não prova previsão funcional nem causalidade.
Não confundir conhecimento de que uma abertura aconteceu com capacidade de inferir que um mecanismo controla a abertura.
O teste neural com Qwen3-VL 2B esgotou orçamento de geração e não produziu classificação utilizável; comparação neural/híbrida inconclusiva.

### 12.4 P62.2 — memória e desenho

abstract_drawing reconstrói por caixas, proporções e relações de contenção, sem contornos originais.
simplify_canvas permite segmentação experimental sob condições ampliadas de fundo claro e antisserrilhamento; a aproximação perde informações e não substitui memória exata.
A correção de colisão de IDs do H-MEM foi ensaiada com concorrência e relógio congelado.
A reconstrução episódica e a abstrata devem coexistir e ser avaliadas por métricas distintas.
A rota ainda não demonstra reconhecimento funcional autônomo, recuperação de oclusões, profundidade ou imagens naturais.

### 12.5 Arquivos e experimentos relevantes

- BRAIN/moac_visual_codec.py
- BRAIN/fundamental_concepts.py
- BRAIN/abstract_understanding.py
- BRAIN/hmem_engine.py
- BRAIN/moac_conceptual_memory.py
- BRAIN/moac_experiment_runner.py
- BRAIN/test_p62_visual_memory.py
- BRAIN/test_p60_visual_scene.py

### 12.6 Estado reportado e verificação independente

A P62.2 reportou 68 testes aprovados, sete retestes P62 após reinicialização, árvore limpa e documentação sanitizada.
Consulta posterior ao supervisor confirmou Kernel na revisão 044444b7, GUI montada e Git local/remoto sincronizados.
O controlador ainda executava revisão anterior, sem evidência de defeito operacional decorrente disso.
A execução de testes foi reportada pelo ambiente local; não houve nova execução independente pelo revisor remoto.
Não copiar métricas de fixtures para o uso cotidiano sem teste real.

## 13. Próximo programa — inferência funcional generalista

### 13.1 Objetivo central

Aprender a inferir funções desconhecidas por transformações observadas e relações conceituais, sem receber a classe funcional durante a avaliação.
A porta é um exemplo de passagem controlável, não uma classe especial a codificar.
Ensinar fundamentos de limite, interior, exterior, conectividade, passagem, suporte, contenção, liberação, movimento, reversibilidade, precondição e consequência.
Relacionar propriedades espaciais a estados temporais; estados a possíveis mecanismos; mecanismos a hipóteses funcionais.
Testar hipóteses concorrentes, evidência insuficiente e contraexemplos.
A causalidade requer distinguir mudança correlacionada de efeito dependente do mecanismo.

### 13.2 Continuidade e identidade

Comparar trajetórias, aparência, geometria, contexto e papéis em múltiplos quadros.
Distinguir transformação, deslocamento, desaparecimento, oclusão, reaparecimento e substituição.
Medição independente de trocas de identidade e recuperação após oclusão.
Não passar sinal de oclusão ao aprendiz quando o objetivo é verificar detecção autônoma.
Preservar hipóteses de identidade concorrentes, admitir abstenção e separar evidência de previsão.
Validar perspectiva e imagens naturais somente em cenas autorizadas.

### 13.3 Educação conceitual e transferência

Professor ensina exemplos contrastivos e relações gerais, não resultados reservados.
Treino, seleção de parâmetros e avaliação cega devem ser separados.
Se corrigir o gerador após ver casos reservados, reclassificar o conjunto como exploratório e gerar outro conjunto independente.
Comparar subgrafos sem depender de IDs locais, posições absolutas, cores ou formato específico quando essas propriedades não definirem a função.
Não permitir que o avaliador entregue o gabarito ao aprendiz.
Comparar rota procedural, modelo direto, grafo relacional, grafo temporal e sistema híbrido; contabilizar custo do professor.

### 13.4 Reconstrução e criação visual

1. Desenhar o que viu: recuperar episódio e evidência.
2. Desenhar o conceito: recuperar invariantes, partes, proporções e relações.
3. Desenhar uma variante inédita: compor possibilidades com restrições explícitas.
4. Desenhar o estado anterior ou possível: separar memória de simulação.
5. Comparar desenho produzido com a experiência por medidas geométricas, relacionais e semânticas.

Remover a imagem original e, nos testes de abstração, os contornos originais da entrada do reconstrutor.
Medir sem acesso à resposta esperada.
Avaliar persistência após intervalo, interferência e reinício.
Uma reconstrução fiel não comprova compreensão causal; uma composição inédita não comprova que a cena existiu.
Integrar ao chat cotidiano após demonstração controlada, sem atalhos exclusivos de frases.

### 13.5 Critérios propostos

| Métrica | Meta inicial, não resultado |
|---|---|
| Conjunto independente | Pelo menos 40 sequências novas |
| Associação temporal | Pelo menos 90% no conjunto definido |
| Precisão funcional entre decisões | Pelo menos 85% |
| Cobertura em evidência suficiente | Pelo menos 80% |
| Falsas associações funcionais | Até 5% |
| Retenção de casos válidos após reinício | 100% |
| Regressão do codec exato | Nenhuma nos testes anteriores |
| Reconstrução sem contornos originais | Avaliação relacional independente |
| Generalização natural e uso cotidiano | Evidência prática separada |

As metas são critérios experimentais iniciais, não garantias. Registrar denominadores, abstenções, distribuição dos casos e incerteza; não otimizar somente uma métrica.

## 14. Métricas, evidência e critérios de promoção

### 14.1 Métricas de qualidade

- Precisão, cobertura, abstenção, falsos positivos e erros de identidade.
- Transferência para exemplos inéditos, mudanças de contexto e modalidade.
- Fidelidade geométrica, relacional, funcional e semântica de reconstruções.
- Retenção após reinício, interferência e recuperação por contexto.
- Execução, efeito e objetivo verificados separadamente.
- Correção e coerência de linguagem e código, em comparação com baseline.
- Latência integral e por fase, chamadas de inferência, tokens, CPU, RAM e VRAM.
- Tempo de ensino, consolidação e custo de recuperação.
- Regressões, erros de ambiente e testes ignorados explicitamente.

### 14.2 Escala de evidência

| Estado | Interpretação |
|---|---|
| PROPOSED / hipótese | Relação candidata, não fato |
| SIMULATED / PASS_SIMULATED | Resultado sob simulação |
| OBSERVED | Evidência observada no canal declarado |
| INCONCLUSIVE | Evidência insuficiente ou orçamento esgotado |
| UNAVAILABLE | Capacidade/canal indisponível |
| EFFECT_VERIFIED | Efeito esperado observado |
| GOAL_VERIFIED | Critério do objetivo confirmado |
| Aprendizagem demonstrada | Retenção e transferência verificadas, não apenas teste de regra |

A nomenclatura acima é explicativa; consultar contratos reais dos módulos para valores exatos de status.

### 14.3 Promoção de competência

Uma experiência de laboratório pode ser promovida somente quando seu contrato é claro, o ganho é medido, os testes de regressão passam e existe transferência demonstrada.
Evitar promover código de fixture, corpus controlado, classificadores específicos de testes ou conhecimento não verificado.
Medir comportamento pelo chat comum e pela aplicação real. O uso de comandos experimentais é evidência limitada.
Preservar reversibilidade e evidência original.
Não substituir memória por banco paralelo, nem usar LLM maior como única solução arquitetural.

## 15. Inventário de módulos Python — mapa de navegação

Lista extraída dos nomes públicos de arquivos na pasta BRAIN na referência técnica desta edição. É um índice de inspeção, não uma declaração de que todos são ativos, estáveis ou integrados. Algumas ferramentas são históricas, de laboratório ou diagnóstico. Os grupos são organizacionais; módulos podem participar de mais de uma camada. Testes com prefixo test_ e subdiretórios não são enumerados individualmente aqui.

### Núcleo, contexto, deliberação e missões

- `BRAINNET.py`
- `abstract_understanding.py`
- `assistant_prompts.py`
- `brainnet_kernel.py`
- `cognitive_apprenticeship.py`
- `cognitive_artifact_intent.py`
- `cognitive_chat_lab.py`
- `cognitive_context.py`
- `cognitive_navigator.py`
- `cognitive_reflection.py`
- `command_catalog.py`
- `context_capture.py`
- `contextual_grounder.py`
- `conversation_policy.py`
- `conversation_router.py`
- `epistemic_ontology.py`
- `fundamental_concepts.py`
- `htn_planner.py`
- `intent_grounding.py`
- `metacognition.py`
- `mission.py`
- `mission_executor.py`
- `mission_manager.py`
- `natural_comprehension.py`
- `policy_network.py`
- `portable_planner.py`
- `router.py`
- `semantic_concepts.py`
- `situated_desktop_intent.py`
- `situated_scene_context.py`
- `strategy.py`
- `system_intent.py`
- `theory_of_mind.py`
- `world_model.py`
- `world_model_engine.py`
- `world_state_compressor.py`

### Memória, representação e aprendizagem

- `autonomous_harvester.py`
- `concept_alchemy.py`
- `concept_cortex.py`
- `curiosity_engine.py`
- `distillation_preparation.py`
- `experience_journal.py`
- `ghrr_core.py`
- `ghrr_spatial.py`
- `hdc_distiller.py`
- `hdc_projector.py`
- `hmem_engine.py`
- `hyperdimensional.py`
- `imitation_learner.py`
- `kiwix_knowledge.py`
- `liquid_reservoir.py`
- `local_distiller.py`
- `long_context_engine.py`
- `memory_consolidator.py`
- `memory_readonly_audit.py`
- `memory_recall.py`
- `pdag_engine.py`
- `pdag_ghrr_extension.py`
- `polysemy_resolver.py`
- `professor_mode.py`
- `qfhrr_core.py`
- `qualia_algebra.py`
- `rem_sleep_engine.py`
- `research_sources.py`
- `resonator_network.py`
- `role_binding.py`
- `situation_fhrr_index.py`
- `situation_memory.py`
- `subconscious_engine.py`
- `teacher_slots.py`

### MOAC e expressão cognitiva

- `architecture_indexer.py`
- `architecture_reasoner.py`
- `code_mapper.py`
- `engineering_agent.py`
- `long_workflows.py`
- `moac_benchmark.py`
- `moac_bidirectional_probe.py`
- `moac_conceptual_memory.py`
- `moac_constructions.py`
- `moac_controlled_learning.py`
- `moac_controlled_teachers.py`
- `moac_discourse.py`
- `moac_discourse_compact.py`
- `moac_experiment_runner.py`
- `moac_focus.py`
- `moac_operator_probe.py`
- `moac_public_study.py`
- `moac_semantic.py`
- `moac_taught_relations.py`
- `moac_teacher_probe.py`
- `moac_vehicle.py`
- `moac_visual_codec.py`
- `moac_writing_transfer_probe.py`
- `visual_composition.py`
- `visual_data_sources.py`
- `visual_goal_verifier.py`
- `visual_layout.py`
- `visual_representation.py`
- `visual_scene.py`
- `visual_simulation.py`

### Percepção e representação de interfaces

- `adaptive_observer.py`
- `app_identity.py`
- `attention_anchor.py`
- `audio_ear.py`
- `control_affordance.py`
- `desktop_facts.py`
- `desktop_visual_grounding.py`
- `focus_isolation.py`
- `foveal_readout.py`
- `paint_app_context.py`
- `perception_eye.py`
- `perceptual_present.py`
- `speech_voice.py`
- `ui_concept_schemas.py`
- `ui_interface_learning.py`
- `ui_knowledge_graph.py`
- `ui_motor_context.py`
- `ui_ocr_grounding.py`
- `ui_ontology.py`
- `ui_scene_graph.py`
- `ui_semantic_memory.py`
- `ui_site_profile.py`
- `ui_tars_protocol.py`
- `ui_vision_classifier.py`
- `ui_world_model.py`
- `uia_chat_readonly.py`
- `uia_control_executor.py`
- `vision_eye.py`
- `visual_attention.py`

### Navegador e leitura situada

- `browser_attention_memory.py`
- `browser_bridge.py`
- `browser_chat_overlay.py`
- `browser_composer_goal.py`
- `browser_context_read.py`
- `browser_diagnostic.py`
- `browser_discovery.py`
- `browser_dom_adapter.py`
- `browser_goal_planner.py`
- `browser_goal_sequence.py`
- `browser_link_grounding.py`
- `browser_local_motor.py`
- `browser_perceptual_fusion.py`
- `browser_pointer_gesture.py`
- `browser_visual_capture.py`
- `embedded_browser.py`
- `internal_browser.py`
- `response_choices.py`
- `situated_web_intent.py`
- `web_llm_bridge.py`

### Motricidade, verificação e controle

- `action_registry.py`
- `actuator_bridge.py`
- `capability_lab.py`
- `causal_trajectory.py`
- `cybernetic_verifier.py`
- `desktop_own_cursor.py`
- `display_motor_geometry.py`
- `effector.py`
- `error_blackbox.py`
- `execution_authority.py`
- `global_proprioception.py`
- `governance.py`
- `homeostasis_gate.py`
- `monitor_navigation.py`
- `motor_intent.py`
- `motor_sequence.py`
- `motor_simulation.py`
- `own_cursor.py`
- `owned_command_sequence.py`
- `proprioception_gate.py`
- `sandbox_mirror.py`
- `shadow_simulator.py`
- `thermodynamic_trajectory.py`
- `virtual_cursor.py`

### Inferência e economia de recursos

- `adaptive_model_policy.py`
- `adaptive_resource_controller.py`
- `dual_tier_arbitration.py`
- `inference_backend.py`
- `inference_capability.py`
- `inference_supervisor.py`
- `model_residency_manager.py`
- `ollama_watchdog.py`
- `simulated_multibrain.py`

### Supervisão, operações, transporte e avaliação

- `autotest.py`
- `bcp_protocol.py`
- `bcp_server.py`
- `chat_chat_outbox.py`
- `chat_chat_transport.py`
- `control_dispatch.py`
- `control_gateway.py`
- `evaluation_archive.py`
- `experimental_lifecycle.py`
- `field_tests.py`
- `git_startup_sync.py`
- `local_supervisor.py`
- `managed_services.py`
- `operations_status.py`
- `owned_processes.py`
- `p1_readonly_bridge.py`
- `p1_uia_diagnostic.py`
- `p25_supervised_once.py`
- `regression_runner.py`
- `remote_evaluation.py`
- `remote_supervisor.py`
- `runtime_selftest.py`
- `supervisor_browser_observation.py`
- `supervisor_monitor_observation.py`
- `telemetry.py`
- `telemetry_status.py`
- `update_manager.py`
- `update_policy.py`

### Interface, workspace, editor e terminal

- `editor_terminal.py`
- `home_layout.py`
- `main_hotbar.py`
- `native_editor_bridge.py`
- `powershell_session.py`
- `project_conversation.py`
- `shell_editing.py`
- `shell_text_menu.py`
- `user_profile_engine.py`
- `workspace_chat_archive.py`
- `workspace_concept_projection.py`
- `workspace_geometry.py`
- `workspace_intent.py`
- `workspace_manager.py`
- `workspace_note_chat.py`
- `workspace_notes.py`
- `workspace_runtime.py`

### Ferramentas de pesquisa, preparação e diagnóstico

- `_fix_bypass.py`
- `_fix_router.py`
- `_fix_ui_tars.py`
- `_test_body.py`
- `_test_brain.py`
- `benchmark_document_assembly.py`
- `cleanup_grounding_etl.py`
- `dataset_io.py`
- `distill_data_generator_72b.py`
- `extract_heuristics.py`
- `generate_contextual_dataset.py`
- `parser_contract.py`
- `probe_mastershell_workspace.py`
- `probe_ollama_workspace.py`
- `probe_real_motor_pipeline.py`
- `report.py`
- `run_p52_slice.py`
- `seed_generator.py`
- `self_inspector.py`
- `skill_loader.py`
- `testar_mundo_real.py`
- `teste_cognitivo.py`
- `teste_maos_isolado.py`
- `train_contextual_colab_filtered.py`
- `train_lora.py`

### 15.1 Outros espaços do projeto

- Interface de usuário: componentes, estilos, estado e integração com o Kernel.
- Inicialização e supervisão: scripts de operação e atualização autorizada.
- Experimentos e relatórios: resultados controlados e evidências de validação.
- Testes: contratos unitários, integração, regressão, sondagens e provas experimentais.
- Conhecimento e extensões: consultar inventário e contrato antes de utilizar; não tratar dados operacionais como documentação pública.

## 16. Checkpoint de continuidade P62.2

Este checkpoint preserva o conteúdo técnico sanitizado publicado na P62.2. As seções anteriores descrevem a arquitetura maior e não devem ser removidas a cada atualização.

### Referências de desenvolvimento

Kernel em BRAIN/BRAINNET.py. Supervisão experimental independente em experimental_lifecycle.py e remote_supervisor.py. Exigir controles locais, instância ociosa, branch revisada e árvore limpa. Distinguir versão do controlador, versão iniciada e montagem da GUI. Não interpretar recibo de transporte como sucesso de uma ação. H-MEM armazena episódios e índice conceitual. Manter experiências isoladas em hmem_test.db temporário. Nunca promover uma hipótese ou fixture como fato.

### P62 — base 8e997a0

Codec de contornos em moac_visual_codec.py. Quatro cenas controladas reconstruídas com igualdade RGB imediata e em processo independente. Canvas WebView2 isolado verificado. O runner admite --reconstruct-scene no cenário grounding. A apresentação completa no chat não foi demonstrada. A experiência de indução anterior usou assinatura de predicados como resumo sem participantes.

### P62.2 — ciclos de diagnóstico e integração

P60 teve duas falhas reproduzidas na base. conversation_prompt pede texto com rota visual dedicada e simple_shape realiza primitivas sem modelo. Os testes agora conferem essas decisões, geometria, ausência de despacho e objetivo não verificado. Nenhuma alteração do roteamento.

O grafo mantém entidades locais, direção, propriedades e referência à aresta. O resumo de predicados continua disponível para a experiência antiga. FHRR ordena candidatos e o encaixe simbólico injetivo decide a correspondência. Ausência de encaixe dentro do orçamento é inconclusiva. Contato e separação são simétricos. Ordem espacial permanece orientada. Estados usam assess_continuity e previsão de centro. Ambiguidade e oclusão não verificam identidade.

Quarenta sequências procedurais de três quadros separadas de três lições. Corrigida uma falha de geração que mantinha a borda fechada em casos positivos. Conjunto exploratório após correção. O detector de caminho branco entre bordas registrou oito aberturas, 24 negativos e oito abstenções com quadro incompleto sinalizado externamente. A consulta após reabrir H-MEM recuperou analogias em 32 casos. Usa a trajetória de passagem já medida, portanto não demonstra previsão funcional nem causalidade. Tempo observado 0,61 s para o conjunto com recuperação, RSS aproximado 76 MB. Nenhuma inferência no detector.

Qwen3-VL 2B local sem saída final em oito lotes corrigidos com 32 tokens cada. Nova tentativa em um lote com 256 tokens terminou por limite com raciocínio interno e sem resposta classificável. Comparação de precisão neural e híbrida indisponível. Não interpretar falhas de geração como respostas negativas.

H-MEM preserva o formato numérico dos IDs com entropia adicional. Cem escritas simultâneas em quatro conexões com relógio congelado foram recuperadas. Desenho abstrato usa caixas, proporções e contenção sem contornos. A atenção opcional para fundo claro usa mediana após segmentação, perde cores em regiões adjacentes e não substitui memória exata. Quantização inicial fragmentou bordas e foi rejeitada.

Em BRAIN executar python -m pytest -q test_p62_visual_memory.py test_fundamental_categories.py test_p60_visual_scene.py test_p61_abstract_understanding.py test_v98k1_1_memory.py. Resultado em duas execuções, 62 e 6 aprovados.

Próximo ciclo requer casos cegos independentes, medição de trocas de identidade e de relações reconstruídas, distinção entre reaparecimento e substituição, suporte, liberação, previsão, perspectiva, professor com resposta final utilizável e validação híbrida. Não há comprovação de aprendizagem funcional geral nem de uso cotidiano pela GUI.


## 17. Regra permanente de manutenção

Preservar os capítulos 1 a 15 como referência arquitetural viva, atualizando-os quando a arquitetura mudar.
Acrescentar checkpoints datados ou por fase, com commit, módulos alterados, evidência, testes, métricas, limitações e próximo experimento.
Manter registros privados em armazenamento local protegido, não em histórico público.
Se houver risco de exposição, reescrever os trechos afetados em linguagem técnica pública; não reduzir a documentação inteira a um changelog.
Não adicionar credenciais, identificadores de sessão, capturas, logs privados ou detalhes de autenticação.
Não afirmar implementação ou validação que o código ou recibo não demonstram.


### P62.3 — integração cotidiana: primeiro incremento (2026-12-06)

Observação real do navegador via supervisor confirmou um campo com semântica de mensagens, multiline e contexto de chat; classificador anterior retornou text_entry. Incremento associa essa combinação como hipótese de compositor, mantendo negativos de pesquisa/formulário/documento e ambiguidade. Recuperação reobserva quando não há candidatos. Composição explícita de referência funcional e conteúdo literal usa foco e escrita existentes, vincula a escrita ao campo confirmado e não envia mensagens nem substitui rascunhos. Trata origem observada separadamente do destino de desenho: solicitação de desenhar o que está na tela/navegador usa a aba interna ativa, se confirmada, DOM layout -> grafo geométrico transitório sem conteúdo -> renderer MOAC. Cores simbólicas, sem pixels, sem memória persistente, sem inferência neural; não é reconstrução completa da tela nem demonstra aprendizagem funcional. Novo diagnóstico remoto read-only devolve só contagens e estados, sem texto, URL ou pixels. Testes sintéticos adicionados; execução no Windows e verificação de interface real pendentes na publicação.


### P62.3 — estado do editor e plano composto

O teste cotidiano avançou até a verificação de rascunho. A guarda anterior confundia estruturas HTML vazias de caret com conteúdo. EDITOR_STATE_SCRIPT distingue EMPTY, DRAFT_PRESENT e UNCONFIRMED sem descartar texto, espaços ou objetos. A mesma guarda precede a inserção, mantendo a verificação posterior e proibindo envio automático. Reprodução anterior em Chromium: 16 classificações e sete inserções aprovadas em fixtures; não no Gemini real. O plano composto reutiliza browser_open_intent para navegador genérico e interno. Regressões de interpretação e preservação de rascunho acrescentadas ao autoteste. Validação Windows e reteste do Gemini ainda pendentes no momento desta publicação.


### P62.3 — continuidade do foco no chat cotidiano

O teste real posterior confirmou navegação composta, foco funcional e desenho estrutural renderizado. Escrita sem delimitador ainda chegava ao interpretador neural. Este incremento usa a referência de foco verificada em RAM, por até 90 segundos, vinculada à conversa, aba, URL, geração, metadados e geometria; consumo único e revalidação de foco antes de escrever, preservando rascunhos e sem envio. O comando composto usa a mesma investigação funcional, com até oito amostras espaçadas sob o orçamento existente para montagem tardia. Não reduz a exigência de candidato único. Autoteste ampliado com montagem tardia, troca de foco/conversa, expiração e rascunho. Validação local e real do Gemini pendentes na publicação.


### P62.3 — envio explícito e verificação de efeito

Teste cotidiano confirmou inserção real no compositor. Comandos de envio e Enter antes caíam em interpretação inválida ou resposta textual sem ação. Incremento encaminha imperativos explícitos ao navegador antes do LLM; rascunho próprio verificado em RAM por até 180 segundos, ligado à conversa/página/campo/texto, consumo único. Envio por controle semântico único e visível, com conferência do rascunho; Enter por evento DOM no editor confirmado, não tecla física/nativa, podendo ser ignorado pelo site. Sem fallback automático, sem formulários ou pesquisa. Verificação independente do esvaziamento, que não comprova entrega. Testes de contrato simulados; validação no Gemini pendente.


### P62.4 — continuidade de diálogo externo

Teste cotidiano demonstrou envio real e resposta de serviço externo, reportada pelo usuário. A resposta anterior de envio não confirmava esvaziamento; perguntas subsequentes caíam no LLM local, confundindo os interlocutores. Incremento registra episódio transitório de diálogo após despacho confirmado, vinculado a aba/geração/conversa, mensagem própria e hashes da observação anterior. Leitura nova de DOM visível distingue papéis de usuário/assistente quando existem indícios semânticos; sem papel explícito apresenta apenas trechos novos após âncora da mensagem como hipótese. Sem catálogo de sites, sem transmissão de texto ao professor, sem persistir conteúdo da página, sem envio automático. Identidade do serviço vem de host/título; modelo neural e provedor não são inferidos como fatos. Perguntas de resposta e identidade entram antes da conversa genérica quando há contexto de navegador. Teste sintético acrescentado; validação do site real pendente.


### P62.5 — decomposição pragmática e fila de objetivos

Problema observado: ações individuais funcionam, mas pedidos compostos e linguagem informal não se transformam em dependências executáveis. Novo contrato de planejamento limitado ao navegador: proposta semântica local, operações tipadas, valores literais do pedido, confirmação explícita antes de efeitos, uma transmissão por plano, verificação por etapa. Reutiliza descoberta, busca, ordinal, composição, envio e leitura existentes. Quando a navegação depende de inicialização da GUI, guarda a fila em RAM e requer continuação explícita, preservando a revogação de autoridade no fim de cada comando; não é execução autônoma integral. Corrigidos separador elíptico de busca, destino após referência ao navegador, erro de uma letra no verbo de envio e leitura independente de turnos atribuídos, com reconciliação read-only de uma navegação de mesma origem após envio. Testes de contrato acrescentados; validação operacional pendente.


### P62.6 — deliberação antes da execução

O filtro lexical P62.5 excluía pedidos sem palavras de escopo, como enviar uma saudação a um serviço nomeado. A rota natural não reconhecida agora consulta um deliberador semântico antes do roteamento genérico; preserva as competências explícitas já verificadas e comandos administrativos. Proposta JSON limitada, com estado observado (host, aba, rascunho confirmado), destinatário e conteúdo literais, GoalFrame compartilhado, pós-condições e execução tipada sem regenerar comandos textuais. Navegação simples por nome pode iniciar descoberta; escrita e envio inferidos exigem aprovação única do plano. Não se atribui autoridade ao professor. A fila ainda depende de continuação explícita na fronteira assíncrona da GUI. Não representa cognição geral nem remoção de todos os parsers legados. Teste de contrato acrescentado; execução real pendente.


## P63 — checkpoint de transferência em 06/12/2026

Desenvolvimento suspenso em `review/p63-checkpoint`, a partir de `88a7ab49cb7489df5add601ca1cdf8e3153e9c83`. Sem promoção operacional. [Mapa de dependências](docs/reports/P63_INTEGRATION.md) da base, com 286 fontes analisadas por AST. Alcance estático não comprova ativação.

- `BRAINNET.py` prioriza a retomada de uma escolha de navegador, competências locais e explicações via MOAC antes da proposta web. `browser_task_plan.py` reconhece a busca com escopo. `moac_taught_relations.py` restringe a recuperação automática supervisionada à lição revisada. `moac_conceptual_memory.py` permite consulta SQLite somente leitura. A procedência de professor permanece distinta da verificação factual.
- Regressão anterior de 26/33 para 32/33. Suíte existente em BRAIN, arquivos test_p62_interface_lesson.py, test_moac_taught_relations.py, test_moac_conceptual_memory.py, test_fundamental_categories.py, test_shared_goal_browser.py, test_workspace_goal_continuity.py e test_moac_chat_vehicle.py. Nenhum teste novo salvo nesta etapa.
- Falha restante em `test_moac_chat_vehicle.py::test_auto_reuse_in_normal_chat`. Uma fonte arquivada sem alegações levou a study_source e à inferência antes do reaproveitamento esperado. O caminho tenta registrar a fonte antes de consultar o professor. Possível gravação incidental no H-MEM durante a regressão. Alteração persistente e alcance ainda não confirmados. Não excluir nem corrigir registros por suposição.
- MasterShell real em perfil temporário com cópia isolada da lição e seleção explícita do laboratório. Antes, 0/4 respostas úteis, quatro pedidos de esclarecimento e 115 tokens reportados. Depois, 4/4 respostas por VEHICLE_TAUGHT_RELATIONS, zero chamadas de inferência e nenhum despacho. Latências de 411,3, 61,1, 65,6 e 84,5 ms para interface gráfica, while, conexão e porta de rede. Resultado limitado à recuperação desses tópicos. Faltam validação da seleção automática supervisionada, generalização e retenção após reinício.
- Continuação pelo ChatGPT. Primeiro verificar em cópia consistente a possível escrita e isolar completamente o armazenamento dos testes. Depois investigar a precedência entre recuperação e estudo, repetir a regressão isolada e validar o perfil supervisionado. Rever também a identificação do destinatário por domínio antes de qualquer ação externa. Não houve reinicialização do Kernel para este checkpoint.


### P63.0a — revisão remota da continuidade (06/12/2026)

Revisão do checkpoint 26011eb: o estudo de fonte arquivada sem alegações precedia a composição por relações recuperadas. 0b0b79f preserva o reaproveitamento de estudos já estruturados, mas posterga novo estudo até a tentativa de composição por memória; a leitura das fundações utiliza índice somente leitura. 8d06747 isola o armazenamento do teste de chat e explicita a fonte arquivada sem alegações na regressão. f08544a separa leitura de escrita no adaptador público do H-MEM, evitando criação incidental de banco ou esquema na recuperação; 901fd7d adiciona regressão para banco ausente e banco legado; 953b2f8 compartilha a fixture de isolamento com a regressão de continuidade do navegador.

Validação nesta revisão: leitura dos arquivos e confirmação da precedência no código publicado; pytest não executado (ambiente remoto sem resolução DNS para clone e sem acesso ao Windows). A possível gravação anterior no H-MEM operacional permanece não verificada; não houve inspeção nem reparo desse banco. Os resultados 32/33 e 4/4 pertencem ao ensaio anterior do Codex e não devem ser atribuídos às novas revisões. Branch operacional preservado em 88a7ab4, sem promoção ou reinicialização. Próximo passo: executar a suíte de sete arquivos em worktree independente com armazenamento de teste; verificar que não há escrita operacional; promover apenas após revisão dos resultados. A P63 ainda é integração parcial da rota conversacional, não planejamento generalista nem aprendizagem conceitual autônoma demonstrada.

### NEURAL-001a — especialista de programação na operação real (06/12/2026)

Base operacional 0b5978f; alterações publicadas diretamente no mesmo branch: 1a9e86c (neural_specialist.py), b94f84d (test_neural_specialist.py), 88dbc88 (BRAINNET.py). No chat textual do perfil mínimo com seleção automática, quando a rota normal precisa de inferência, uma indicação limitada de domínio de programação seleciona Coder 3B, com possibilidade de reutilizar Coder 7B residente em BALANCED e preferência 7B em DEEP. Consulta ao catálogo e /api/ps do Ollama, somente leitura; a telemetria distingue bytes informados na VRAM e fora da VRAM, sem alegar residência física na RAM. Não altera seleção manual, planos estruturados, atuadores, comparação fria ou memória operacional. Eventos de raciocínio registram specialist_role e residency_before. O modelo instalado pelo usuário teve 100% GPU, 2,2 GB, 4096 contexto e 20,38 tokens/s em ensaio aquecido anterior; não é medição desta integração.

Validação isolada: 3 testes passaram em Linux (0,06 s); hashes dos dois arquivos publicados correspondem aos arquivos testados. Conexão do Kernel revisada por leitura, sem regressão integral, sem execução Windows confirmada. A indicação lexical de domínio é apenas seleção de modelo, não compreensão conceitual ou autoridade. Ainda não implementados: streaming seletivo SSD/RAM/VRAM, prefetch real, MTP externo e verificação de tokens especulativos pelo backend. Não confundir a disponibilidade dos módulos com ativação. Não houve alteração em configuração local, supervisor, bancos ou modelos. Teste cotidiano: seleção automática, esforço FAST, pedido de implementação com testes em Python; observar model_selected e Coder 3B no Ollama. Regressão e recibo de aplicação pendentes.

### Integração cotidiana — chat → editor local (06/12/2026)

A solicitação "Implemente uma fila de tarefas com prioridade e testes em Python" antes chegava a LLM_FALLBACK e retornava somente explicação com ordem de prioridade contraditória, 81,9 s e duas inferências (relato do usuário). Novo caminho no perfil mínimo e modo auto, sem notas selecionadas: indicação conservadora de projeto Python novo (não parser semântico geral) → uma chamada estruturada editor_project com seleção de especialista já existente, limite 2400 tokens/4096 contexto e até 170 s dentro de orçamento 180 s ou superior → dois arquivos com nomes fixos, AST e presença estrutural de assert → rascunho em RAM → abertura do editor real pela MasterShell. Nenhum arquivo existente é modificado. Revisão local explícita cria solution.py e test_solution.py em BRAINNET_GENERATED/<id> por criação exclusiva; pasta ignorada no Git, não promovida nem executada automaticamente. Rascunho pendente não é substituído silenciosamente. Motor Rust não é requerido para esse fluxo novo. Alterações: 15d6da8, 290dc68, 43f94bd, f4e83e4, 6b4e320, a669f1b, 10dd590. Não confundir AST com correção funcional; testes gerados não executados, conteúdo não aprendido como fato. O editor já possui leitura e proposta de alteração sobre fonte selecionada, mas o novo caminho não edita arquivos existentes pelo chat nem executa testes arbitrários.

Validação isolada Linux: 4 testes do módulo editor_agent/test_editor_agent (hashes dos arquivos conferidos), com neural_specialist exato e recorte safe_parts/checked_path do editor original conferido por FNV; mais 2 testes do recorte exato de _prepare_editor_project, inferência simulada, conferindo uma chamada e truncamento sem retry. Total 6 aprovados; não é teste integral de Kernel/GUI/Windows/Ollama. Não houve confirmação de reinicialização, build Vite nem latência real. Teste manual: repetir pedido no chat auto com modelo automático e esforço rápido, revisar dois arquivos e criar somente se correto; executar testes revisados pelo usuário em terminal local, sem afirmar sucesso antecipado.

### Editor — recuperação de geração inválida (06/12/2026)

Relato real: a rota de projeto foi ativada, mas retornou ValueError genérico. Não se recuperou a resposta original, portanto a causa específica permanece desconhecida. Substituída a geração JSON de dois arquivos por geração Python em duas etapas, com testes condicionados à implementação real e uma única regeneração compartilhada em caso de rejeição estrutural. Mantém o mesmo modelo nas etapas subsequentes, seleção automática/manual existente, orçamento máximo de 3600 tokens de saída e 300 s para o caminho específico (1200 tokens e 95 s por chamada). Diagnóstico informa etapa, motivo, modelo e tokens; AST, importação de solution e presença de asserção não comprovam comportamento. Nenhuma execução de código gerado, criação de arquivo sem confirmação ou alteração de memória. Cinco testes isolados aprovados em Linux (inferência simulada, parse original reproduzido); hashes dos módulos novos iguais aos testados. Build, inferência Ollama local e regressão integral ainda não verificados. Base f41aab6 inclui o trabalho mais recente do designer; publicação conjunta por fast-forward, sem reinício intermediário.


### MEM — incorporação dos incrementos 001–007 à versão atual (06/12/2026)

Por autorização explícita do usuário, a partir da base operacional `cf30fe5f032fd4dbe2c84480eb4c4b74676eb1e2`, foram incorporados os 20 arquivos ausentes (13 fontes/testes em benchmarks/memory e 7 relatórios em docs) do HEAD de memória `cd9e4be6830ea37c701246c60a7a44690c021cf8`, por identidade dos blobs, sem mesclar a árvore antiga. As três guardas de retenção MEM-006, correção de integridade MEM-P63-02 e testes/ablação P63 já presentes foram preservados; nenhum arquivo BRAIN/, GUI, configuração, banco ou supervisor foi alterado. MEM-001 abstração relacional, MEM-002 memória reconstrutiva multimodal, MEM-003 recuperação por pistas, MEM-004 lacunas, MEM-005 manifesto de preservação, MEM-006 acessibilidade e MEM-007 associação aproximada permanecem experimentos explícitos, não ativação no chat. Não reclassificar hipótese como observação, ativar REM ou escrever automaticamente em memória operacional. Validação desta incorporação: reexecutados 11 testes de retenção (0,06 s), seis casos de analogia e duas guardas MEM-001, arquivos locais com blobs idênticos ao remoto. DNS GitHub impediu clone integral neste ambiente; demais testes históricos não foram reexecutados nesta rodada. A transferência cognitiva real entre modalidades e benefício causal da memória ainda dependem de validação no consumidor, regressão integral e execução local do benchmark de ablação já existente. Não houve reinício nem confirmação de aplicação em A:\BRAINNET.

Para reprodução em checkout de teste: `PYTHONPATH=BRAIN python -m pytest -q benchmarks/memory` (Linux; no PowerShell, definir `$env:PYTHONPATH='BRAIN'` antes do comando). `python benchmarks/memory/relational_probe.py` executa o ensaio relacional sintético. Não executar sobre bancos operacionais.


### R10 — Diretriz Central × WAVES (07/12/2026)
D1/D2 reconciliados com a versão operacional R9 bf1e97d, preservando pesquisa e memória; W7e.1 consome hipótese estrutural na rota relacional real, com quatro premissas relidas, sem aprendizagem factual automática. D2 opt-in, FHRR sombra opt-in, ranking exato padrão. [Registro técnico, validação e próximos passos](docs/MCOA_WAVES_INTEGRATION_R10.md). Não confundir teste de trecho real do bridge com Kernel/PC integral; sem confirmação de instalação local.
