# BRAINNET — R03 / CHAT 3
- Estado: READY para consolidação; P01/P02/P03/P04/P20 parcialmente atendidos; não RUNTIME_VERIFIED.
- Base comum: d52e1c4bc259f34fa15c58ee26d58fc41ca90e71.
- Branch: round/R03/chat-3; HEAD de código: 6d842305a4cdadaeac108436c1366bca3aefab81. O commit deste log encerra a entrega.

## Alterações
- BRAIN/visual_temporal.py: TemporalRegion compara regiões consecutivas por 1024 células de luminância. Estados BASELINE, STABLE, CHANGED, RATE_LIMITED, INVALID_TARGET, AUTHORIZATION_REQUIRED, CONTEXT_CHANGED, UNAVAILABLE, CAPTURE_UNAVAILABLE.
- BRAIN/visual_attention.py: observe_temporal_roi(app=..., roi=..., authorized=False, process_started=None) e clear_temporal_roi(). Reutiliza a instância de atenção existente, lock, relógio, contexto e RealVisionEngine.capture_screen_region. Nenhum worker/loop novo, captura em segundo plano, OCR, VLM, dependência, banco ou configuração.
- ROI dentro da geometria autorizada, máximo 307200 pixels por tentativa; teto nominal de cinco tentativas/s neste caminho, sem garantia de FPS real. HWND/PID/nascimento do processo/geometria revalidados antes e depois. Mudança de contexto, falha, revogação ou ROI diferente descarta a referência. Intervalo acima de 2 s inicia nova referência. Retorno contém fração de células alteradas, diferença média de luminância, caixa no grid 32x32, tempo monotônico e proveniência geométrica; sem imagem ou texto retornado.
- Limiar fixo de 16 níveis de luminância é heurístico, não calibrado. Mudança de iluminação, rolagem e oclusão podem gerar diferença; não prova movimento de objeto, identidade semântica ou visibilidade exclusiva da janela. Nenhuma autorização de ação. Baseline reduzida em RAM (1024 bytes de luminância, ainda dado derivado de imagem); o consumidor precisa chamar clear_temporal_roi no término/cancelamento. A janela de comparação expira após 2 s, mas os bytes só são removidos no próximo processamento ou clear explícito.
- A frequência é específica do novo caminho, não teto global combinado de todos os sensores; duração de captura nativa não garantida. Não iniciar automaticamente.

## Testes
- 7 testes unittest realmente executados em Linux (0,005 s), imagens PIL sintéticas, relógio/contexto/captura injetados: baseline/estável/alteração localizada, limite de frequência e intervalo, revogação, ROI inválida, mudança durante captura, PID reutilizado/dimensões incorretas e mudança de ROI.
- Hashes Git blob dos arquivos locais testados conferidos idênticos aos publicados: visual_temporal.py 7bfa4734ee8c54bb171319efc706d5e6c59e9314; test_visual_temporal.py 77e350d4f940f1b998eed822a012234b8cca800d. O wrapper de visual_attention.py foi inspecionado por leitura, não executado no checkout. Comando para integração: python -m unittest discover -s BRAIN -p test_visual_temporal.py -v.
- Não executados: regressão integral, captura Windows real, carga CPU/GPU, teste em vídeo, consumidor do Kernel. Não reivindicar percepção contínua operacional nem 60 FPS.

## Contrato
- Chat1: somente consumidor confiável e já autorizado pode chamar método no VisualAttentionManager existente, usando ROI explícita e identidade atual de janela. Não transformar pedido textual em autorização. Revalidar/cancelar antes de cada chamada; limpar referência em finally e na revogação; respeitar orçamento de recursos. Sem autorização ou instância existente, manter inativo. A chamada é síncrona; não bloquear loop principal. Não há mudança no Kernel pelo Chat3.
- Chat2: métricas temporais são evidências de mudança de luminância, não conceito, episódio admitido ou fato sobre identidade de objeto. Sem gravação automática; relógio monotônico é local à sessão.

## Próxima rodada
- R04: percepção auditiva incremental com captura explicitamente autorizada, local e limitada; preparar contrato temporal comum para futura fusão audiovisual. Não iniciar antes do corte R03.
- Sem alterações no Kernel, supervisor, memória, GUI, dados locais ou branch operacional. Chat1 coordena publicação conjunta.
