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

Atividade sem finalidade externa: preservar o ruído em laboratório isolado, medir regularidades e não confundir previsibilidade com significado.
