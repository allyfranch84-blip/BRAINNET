# P54.3A — memória regional de trabalho

Base: 83256a698b6d2f17d37a3e5283e300ea0c405cef (P54.2). O usuário informou 18 testes locais aprovados em 0,81 s na base.

A atenção conserva até 64 regiões por 120 s (configuráveis), em RAM, indexadas por identidade de janela/processo, geometria e região física. A consulta explícita `remembered_regions(hwnd=..., pid=..., window_rect=...)` não captura pixels nem executa OCR. Uma memória é apenas uma pista, sempre marcada REMEMBERED, sem autorização de ação. Uma captura posterior pode confirmar a revisita e comparar o hash reduzido com a observação anterior, mesmo após uma mudança de foco. Isso não demonstra identidade de objeto, permanência contínua ou igualdade de texto. Nenhuma imagem, texto OCR ou hash é exportado pela consulta.

Quatro testes simulados foram adicionados: revisita, expiração/capacidade, separação por janela/geometria e observação limitada. Revisão estática realizada; execução Python ainda pendente no ambiente local.

Limites: memória de sessão, não persistente entre reinicializações; não identifica conceitos por si só, não seleciona automaticamente a ROI, não reutiliza OCR, não substitui ontologia ou AttentionRegistry. HWND/PID podem ser reutilizados; pistas antigas precisam ser revalidadas. P53, P54 e P55 continuam parciais. Nenhum atuador, captura física, movimento de arquivo real ou envio de mensagem foi executado.

Teste local a partir de BRAIN:
`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py`
