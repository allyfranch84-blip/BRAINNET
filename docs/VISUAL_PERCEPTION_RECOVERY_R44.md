# R44 — recuperação de percepção em hardware restrito

Evidência de campo (25/12): GÊNESE amostrava a 1,27 FPS; 134 quadros, 118 diferenças de pixels, apenas um triângulo candidato, YOLOX DISABLED e DeskForge RAM_START_MARGIN. Isso não prova que o VLM esteja incorreto nem que todo movimento corresponda a mudança semântica.

## Implementação

- Quando a tarefa de primeiro plano está ocupada, a GÊNESE mantém uma análise geométrica reduzida (lado máximo 320, intervalo de 4 s), sem disparar YOLOX ou VLM concorrente. A captura automática continua limitada a 0,5 FPS nessa condição, com controle de custo e descarte de cena obsoleta. Não transforma diferenças de pixels em identidade.
- Na pergunta visual explícita, se o especialista não estiver disponível, o caminho local pode agora reusar um quadro registrado para geometria, OCR único e o grafo atual de controles. O mesmo monitor, identidade, assinatura dos controles e orçamento são reconferidos; quadros históricos não são unidos à UIA atual. As informações são hipóteses de leitura, não autoridade para clicar. Não envia imagens ou textos a serviço remoto.
- O OCR passivo continua desligado; não há captura adicional permanente nem inferência concorrente. /visao continua status distingue configuração, amostras e presença de OmniParser, PaddleOCR e ativos opcionais. Arquivo presente não prova funcionamento.
- /deskforge estado informa última memória livre e mínimo efetivamente usado naquela etapa (preload e partida têm limites distintos). Os limites de segurança não foram reduzidos.
- YOLOX agora aceita perfil de pré-processamento explícito por BRAINNET_VISUAL_YOLOX_PROFILE. O default bgr_raw_v1 foi preservado para instalações existentes. O [demo oficial da tag 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/blob/0.1.1rc0/demo/ONNXRuntime/onnx_inference.py) usa RGB com normalização ImageNet, portanto o modelo oficial dessa revisão deve ser configurado com rgb_imagenet_v1. Baixar o [ONNX Nano oficial](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) separadamente, registrar sua integridade, configurar caminho absoluto e SHA256 antes de reiniciar o Kernel/supervisor. Não há download automático.

## Critério de aceitação de campo

1. /visao continua status e cena durante uma tarefa: recibos novos de geometria, detector FOREGROUND_DEFERRED quando ocupado.
2. /deskforge estado: comparar a margem medida e a exigida, sem forçar inicialização abaixo do limite.
3. Perguntar o que está no monitor com DeskForge indisponível: observar CPU_SCENE, número de controles e OCR, sem alegar VLM usado. Repetir em Calculadora, Paint e ChatGPT, mudando posição e foco; nenhum gesto automático.
4. Quando YOLOX for configurado, testar objetos COCO conhecidos e imagens negativas; não confundir suas 80 classes com funções de GUI. A inferência no Windows do usuário e a qualidade semântica generalizada permanecem pendentes.
