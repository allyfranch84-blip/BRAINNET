# BRAINNET — R04 / CHAT 2

Estado: PARTIAL — incremento encerrado para consolidação; RUNTIME_VERIFIED pendente.
Base comum: 81eec6075c4dec8e935362404403932b72fe0dc2 (HEAD operacional confirmado; STATUS R03 e autorização do usuário). Branch round/R04/chat-2 criada dessa base. Código 4b5134e700ca7c537a5298e23421342a07b17fc3; testes f390832525ce26078b44c32a02ba3d7bb73b7ef5; HEAD final inclui este log.
Logs R03/CHAT1, CHAT2, CHAT3 e INTEGRATION considerados; M05/M06/M07/M13/M19 parcialmente trabalhados.

## Incremento
- BRAIN/episode_reconstruction.py: recover_episode(memory, scope, cues, *, limit=16) reaproveita HMemEngine.recall_episode_concepts da R02 e a ideia de âncoras exatas/abstenção do MEM-003. Até quatro pistas (subject, object, subject_label, object_label), limite de 1..31 unidades por busca; interseção de IDs de episódios. Não cria outro índice, armazenamento, LLM ou esquema.
- NO_MATCH, AMBIGUOUS (IDs candidatos), SEARCH_INCOMPLETE (qualquer consulta truncada), RECALLED_PROPOSALS (um episódio). Reconsulta as unidades do episódio, revalida pistas, escopo, referência, existência e identidade do episódio. Erros de memória/evidência propagam, sem fabricar recuperação. Pistas se aplicam ao episódio inteiro, não necessariamente à mesma relação.
- Recupera trechos semânticos e relações conceituais armazenadas com IDs de fonte/unidade. Não acrescenta conteúdo ausente. Visual CODEC_REFERENCE_ONLY indica apenas contexto moac-contours-1 existente, não reconstrução ou integridade de imagem; demais UNAVAILABLE. Áudio NOT_RECONSTRUCTED. Não retorna raster, waveform ou payload bruto. Não promove hipóteses a fatos, não autoriza ação, não escreve nem captura.
- benchmarks/memory/test_episode_reconstruction.py: 11 casos de contrato.

## Testes efetivos
Linux, python -m pytest -q, em /tmp/brainnet_r04: 11 passed in 0.06s. Código e teste completos reproduzidos localmente, hashes Git blob coincidem com os arquivos conferidos pelo conector: fbcec293f15e92a823a34e796d999e5e4173a92c (código) e 7ddf09290d847d768a9d8b79445e3eb797d8d1f6 (testes). Normalização reproduzida da função normalized existente; memória simulada explicitamente. Casos de ambiguidade, pistas parciais, recuperação semântica/conceitual, escopo, truncamento, episódio removido, referência incompatível, pistas inválidas.
git ls-remote falhou nesta sessão por DNS (Could not resolve host: github.com). Sem checkout integral, SQLite real, testes nativos, visual/audio real, regressões R01..R03 ou Windows. Reproduzir: $env:PYTHONPATH='BRAIN'; python -m pytest -q benchmarks/memory/test_episode_reconstruction.py benchmarks/memory/test_r02_episode_concepts.py benchmarks/memory/test_shared_concept_recall.py

## Contratos
Chat 1: chamar recover_episode apenas com H-MEM existente, escopo autorizado e pistas estruturadas explicitamente selecionadas. Não converter texto arbitrário em autorização, não executar efeitos com base na lembrança. AMBIGUOUS exige evidência adicional; SEARCH_INCOMPLETE não implica inexistência. Tratar erros e não expor evidência privada em log público.
Chat 3: CODEC_REFERENCE_ONLY não comprova imagem reconstruída; codec existente ainda requer validação em laboratório e autorização de acesso. Observação auditiva com relógio monotônico local não equivale a experiência admitida. Nenhuma captura ou gravação automática.

## Limitações e próxima rodada
Recuperação por pistas exatas, não fuzzy/FHRR nem desambiguação autônoma; não há snapshot transacional único sob escritores concorrentes. Revalidação final não substitui consistência transacional. Não promove MEM-001..007 integralmente; guardas laboratoriais e retenção não modificadas. R04 não executa decodificação visual, reconstrução auditiva ou preenchimento de lacunas. Próximo: analogia/polissemia com evidência e abstenção (R05), após corte conjunto. Sem edição de Kernel, sensores, GUI, supervisor, P-DAG, operacional ou dados reais; não iniciar R05.
