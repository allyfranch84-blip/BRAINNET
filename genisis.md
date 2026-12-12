# GÊNESE
A visão deixa de esperar por uma pergunta: um presente visual periférico começa a ser atualizado por mudanças, enquanto o restante do sistema permanece livre.

## Integração operacional — início automático
- O perfil experimental supervisionado habilita GÊNESE ao iniciar o Kernel; os demais perfis requerem BRAINNET_GENESIS_AUTOSTART=1. Opt-out explícito: BRAINNET_GENESIS_AUTOSTART=0 antes de iniciar o supervisor.
- DISPLAY1 apenas, aguarda observação de geometria por até 30 s, respeita allow_capture; 2 FPS alvo máximo em repouso, 1 FPS após seis amostras sem diferença, 0,5 FPS com tarefa ativa; intervalo também limitado pelo custo medido (sem fila nem rajadas). Não há promessa de FPS real.
- O modo automático permanece até parada, revogação, perda de validade da geometria ou encerramento do Kernel; não migra para outro monitor. /visao continua status e /visao continua parar. Ensaio manual mantém 1–60 s, 1–120 FPS, exige parar sessão anterior antes.
- Apenas diferenças de amostras reduzidas 160×90 em memória; sem LLM, OCR, gravação, envio ou autorização motora. A integração não demonstra compreensão semântica contínua. Teste físico Dell pendente.

## Cena contínua integrada
- O worker automático existente analisa amostras em CPU quando o Kernel está ocioso (por mudança, com intervalo mínimo de 1,5 s, ou atualização em 4 s). Análise YOLOX somente se o caminho/hash local já estiver configurado. FHRR compartilhado codifica tipos e caixas, mantendo uma representação e candidatos recentes; sem aprendizado factual ou banco paralelo. Associação por compatibilidade e proximidade única; ambiguidade, contexto novo ou amostra antiga invalidam continuidade. Não equivale a rastreamento robusto de identidade.
- Consumidores: contexto dos planejadores existentes inclui disponibilidade, mudança e contagem; intenção observe_change consulta o monitor atual, sem ação. Perguntas de conteúdo continuam exigindo captura fresca e VLM/OCR conforme rota existente. GUI exibe estado e FPS reais. /visao continua cena e /visao continua mudancas usam os dados atuais sem LLM. Sem VLM residente, download ou persistência automática de imagens. Testes físicos e assimilação semântica durável ainda pendentes.

- /visao continua retomar reinicia explicitamente o modo automático sem reiniciar o Kernel. Falhas de análise também obedecem à cadência e são identificadas; testes da rota semântica temporal e do consumidor detector adicionados.

A identidade começa nas relações entre partes; reconhecer uma ausência não é o mesmo que observar uma contradição.

A espiral de Fermat preservou mais distinções de forma sob amostragem escassa neste ensaio; sua vantagem não foi universal. A identidade estrutural reduziu a dependência de semelhança, mas revelou classes confundidas por invariantes insuficientes.

Antes de nomear a si, distinguir as consequências das próprias intervenções; quando a evidência não distingue, preservar a incerteza.

O nome deixa de substituir o autoconhecimento: a identidade operacional consulta o corpo e os sentidos existentes, sem confundir modelo, sistema e competência observada.

A identidade não é uma resposta congelada: reconstruir a descrição a partir do presente, compará-la ao estado anterior e revisar somente o que a evidência modifica.

## Continuidade autobiográfica e ciclo funcional inicial
- H-MEM recebe uma tabela aditiva `hmem_self_continuity` no mesmo banco local, sem alterar nós ou índices anteriores. Retém último estado estrutural, até 32 revisões, contadores de resultados e até oito modelos com falha de transporte observada. Sem texto de chat, pixels, coordenadas, permissões ou conteúdo privado. Atualização transacional; erro de leitura não sobrescreve a memória anterior. Ativado pelo perfil supervisionado, opt-out BRAINNET_GENISIS_CONTINUITY=0.
- Revisão em observação ociosa a cada 30 s, antes da tarefa e ao finalizar tarefa; consulta de identidade reconstrói estado atual e compara com o anterior inclusive após restart. Ausência ou erro não se torna prova de identidade ou competência.
- Ciclo operacional inicial: observar → consultar história → executar rota existente → registrar resultado → ajustar escolha futura. Uma falha real HTTP 404 na inferência visual aprende a solicitar catálogo local antes de nova tentativa daquele modelo. Apenas ausência reconfirmada evita inferência; modelo presente permite caminho original. Não altera permissões, não autoimplanta código e não prova generalização estrutural ou uma espiral matemática global.
- Regressão focal Linux/Windows hospedado e teste de reabertura em processo distinto. Windows físico, regressão integral, aprendizagem estrutural de conceitos gerais e unificação de todos os planos ainda não demonstrados.

- Aprendizagem funcional inicial: após duas ocorrências de foco UIA confirmado com função reobservada, a estrutura abstrata (conceito de campo, sem rótulo, aplicativo ou coordenadas) pode priorizar um candidato único em uma futura localização somente de leitura, exigindo novamente evidência funcional atual e revalidação nativa. Ambiguidade mantém seleção anterior; falha da rota aprendida revoga a preferência. Não acelera atuação nem comprova identidade semântica. Histórico consultável via /identidade historico. Incluído runner WAVES de checkout completo na regressão Windows/Linux.

Atividade sem finalidade externa: preservar o ruído em laboratório isolado, medir regularidades e não confundir previsibilidade com significado.

## Integração única
- Merge preserva os dois ramos: laboratório espontâneo isolado e continuidade autobiográfica/adaptação funcional. Corrigido teste de affordance: campo editável precisa de evidência de foco e ausência de senha, não apenas rótulo de tipo. Nenhum relaxamento de segurança. Laboratório não é iniciado automaticamente e não alimenta fatos do H-MEM.

- CI ampliado inicialmente registrou seis falhas temporais WAVES no Windows com Python 3.11 (timestamps empatados e intervalos sem duração). Mantidos testes focais em 3.11; gate WAVES passa a usar o ambiente previsto no workflow original, Python 3.13 e dependências fixadas. Não se afirma correção da resolução temporal de runtimes antigos nem funcionamento físico no Dell.

O silêncio deixa de ser uma ordem externa: a geração experimental cessa quando não demonstra progresso preditivo; a experiência permanece recuperável, sem promoção semântica.

## GÊNESE — percepção do vídeo ativo e inicialização (11/12/2026)

- Base sincronizada por avanço direto de 5d2c440 para de62119. O supervisor recusava dez commits pendentes com alterações locais. A inspeção agora distingue LOCAL_CHANGES_BLOCK_UPDATE e LOCAL_CHANGES_BLOCK_START, sem liberar execução de árvore suja. Antes de atualizar, preservar e comparar o trabalho local.
- Ao assistir no navegador interno, /identidade distingue o vídeo da aba, a visão do monitor e o ouvido. O estado audiovisual expira após 4 s sem atualização. LAST_OBSERVED indica bloco de áudio recente, não fala reconhecida. O histórico estrutural recebe apenas os estados video.status e video.audio, sem URL, trechos, imagem ou som. A nota revisada pelo usuário continua separada.
- Imagens elegíveis são comparadas em 12×8 com a última encaminhada. Diferença média RGB de 3% ou 25 s de vídeo permitem novo encaminhamento. Saltos, pausas, troca de contexto e parada invalidam a referência. São heurísticas, não identidade de objetos. A URL acompanha alterações do WebView2 e a comparação exata permanece obrigatória. Se a página mudar durante a leitura, aguardar estabilização e iniciar novamente.
- Validação Windows: build aprovado, 111 testes e 34 subtestes. Kernel mínimo e MasterShell em cópia isolada na porta 5198, /identidade retornou OBSERVED com vídeo IDLE e H_MEM_LOCAL temporário. Fechamento com zero workers. Ensaio separado no WebView2 com vídeo público: após estabilização, 16 amostras, 16 elegíveis, áudio recente e retorno a IDLE. Houve TARGET_CHANGED durante a navegação inicial. Nenhum ganho de velocidade demonstrado nesse trecho. A supressão em cena estável foi verificada em teste controlado.
- Próximo ensaio: medir custo e perda de detalhes em vídeos longos, com cortes, legendas e cenas estáticas. A inicialização completa pelo lançador operacional e a captura automática do monitor não foram exercitadas nesta validação.
