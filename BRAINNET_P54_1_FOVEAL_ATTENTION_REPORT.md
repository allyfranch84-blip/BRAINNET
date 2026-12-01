# P54.1 — atenção foveal, etapa inicial

Branch `codex/p53-cognitive-file-organization`, base `0ecd6c7`.

O caminho passivo `VisualAttentionManager.observe(roi=...)` agora utiliza
`RealVisionEngine.capture_screen_region` quando disponível. A captura acessa
somente o retângulo físico solicitado pelo MSS, sem salvar a imagem em disco.
OCR continua desabilitado por padrão; a janela e os controles são observados
pelas fontes existentes quando disponíveis. Não há autorização de ação.

## Testes e medições

`python -m pytest -q test_foveal_attention.py test_visual_attention.py`:
12 aprovados em 1,98 s. No teste simulado, ROI 160×80 capturou 12.800 pixels,
zero pixels enviados ao OCR, zero chamadas LLM/VLM e zero capturas integrais.
O tempo de 1,98 s é duração da suíte, não latência de captura real.

## Limitações

Ainda não foram medidos CPU, RAM, OCR frio/aquecido ou captura física real.
Não há generalização factual entre duas interfaces, memória espacial persistente
nem verificação de objetivo por este patch. O caminho P55 não foi conectado;
nenhuma mensagem foi inserida ou enviada ao ChatGPT.
