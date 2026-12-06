# Validação gráfica parcial GUI-CONSOLIDATION-01
Base 120ca4dce689867f24cba403dbdecfbedde11a2a. Correção localizada de contraste de foco nas superfícies de trabalho; --cyan -> --text nos seletores já existentes de p51.css e nativeEditor.css. Preservados forced-colors, terminal #8ec9ff, temas e Home; nenhum Kernel/host/bridge.
## Regressão conjunta de módulos
Node 22.16.0 Linux, node --test *.test.mjs, 88 passed, 0 failed/cancelled/skipped, 129.118522 ms; sete arquivos completos locais conferidos por git hash-object: ddd973b725457b50f291bb78eeab947358f3c378, e5bb17c7504b2d4179a4d7ee633468a7e9b50326, 8eb975bf84d24fab9f0f6f37fbe79e2c3e0637f9, 262eac0858804cc05be2dda05a369621b33a56b8, c3f7d4592c929681c325b2ddde04b199b65fbad6, 35ef98b9a082e168ffb88de15ed1d343c248aaa2, 13582b858eb873e8cbe5fccfd1d04c4f15161f87. Fixtures, não Kernel real.
## Contraste calculado
Paletas extraídas do themes.js f9080e60b5ef67b0cb2ac6195a9d4bd521cd04a0 no runtime do conector. Composição alfa RGB plana sobre bg-a/bg-b, cell e chip; mínimo por tema nas oito superfícies, luminância relativa WCAG. Valores não são amostragem de pixels reais nem certificação de acessibilidade.
| tema | texto/foco novo | foco anterior |
|---|---:|---:|
| Neural | 13.27 | 10.85 |
| Claro original | 9.70 | 1.85 |
| Graphite | 11.18 | 6.70 |
| Midnight | 9.88 | 4.65 |
| Forest | 9.24 | 6.82 |
| Paper | 11.60 | 4.94 |
| Aurora | 10.35 | 8.02 |
| Cobre | 9.90 | 6.91 |
| Cerâmica | 10.10 | 4.93 |
| Lavender | 9.27 | 4.70 |
Muted pode ficar abaixo 4.5 em Claro/Paper/Lavender; não substituir globalmente. Alvo de foco 3:1 e texto normal 4.5:1 para estas superfícies planas. Outros fundos, estados e componentes não avaliados.
## Chromium
Linux headless Chromium 144.0.7559.96, Playwright: 200 casos (10 paletas x 3 larguras 220/320/800 x 6 estados + 20 lite/reduced), sem falhas. HTML estático reproduz componente CognitiveActivity, regra bn-live-message e controle editor/terminal; CSS orb e nativeEditor inteiros exatos (96bfe7d8f7fd1717217eab0d520399ea32a0d29d e 87a2da04f2ff82bc69d275873ce093df3c5ec374); valores das paletas copiados, não import React. Confirma largura orb 44px, ausência de overflow interno para texto longo, cores computadas, pausa/stop, lite/reduced. Controle editor Claro por teclado Tab: outline rgb(11,157,106) antes, rgb(20,21,27) após CSS substituído; terminal rgb(142,201,255) preservado. Foco p51 corrigido por analogia ao seletor, não testado individualmente no Chromium. Não mede FPS/CPU/GPU nem renderização completa. 
## Pendências
React/Vite e Windows ainda não executados; dependências React/Vite não disponíveis neste runner. Regredir layout nativo, foco em controles reais, forced-colors, zoom, temas, terminal e Home antes de release. P63 mantém decisão de integração, não bloquear P0. Não ativar produtor GUI008, nem GUI002/005 nesta revisão. Sem merge, deploy ou restart.
