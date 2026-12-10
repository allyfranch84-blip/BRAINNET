# Visual R1 — continuidade técnica (2026-12-10)

Base operacional auditada: 02abb94de8d326d6dda43a75fa34a7f25f6e0e0e.
Escopo autorizado: expandir criação e abstração visual existentes, com foco em reutilização procedural, hipervetores e mielinização. Incremento mínimo: quatro macros declarativas (polyline, polygon, arc, wave) compiladas para linhas v1 existentes, conectadas ao schema, prompt, parser e reparo de visual_scene.py. Sem novo orquestrador, dependência, banco, permissão, mudança de GUI ou código arbitrário executado. Limite de 64 primitivas finais, 48 segmentos por macro, paleta e geometria v1 preservados. Polígono é contorno, não preenchimento. Onda é ilustração, não medição.

Evidência: 10 testes isolados passaram (5 subtestes, 0,07 s) em Linux, com arquivos conferidos por git hash-object contra blobs remotos: visual_primitives.py 3cba455b68b7da1317ed94a0689f09005ad0aa65; test_visual_primitives.py 5c932744f8874b33ca0e15d3df2a04e4ddf3c8c2. Cinco testes de integração foram publicados, não executados no checkout integral: DNS do ambiente impede git ls-remote/checkout. Alteração do visual_scene.py baseada no blob original cf4a033c5e75566008f075bb7d6b1917f6bf5689 com substituições de contexto únicas; blob resultante 821876ca41d3f331b6a75d8ebb844e3285889dec. Não declarar execução Windows, regressão completa ou aprendizagem validada. Não houve reinício nem instalação local.

Validação seguinte: python -m pytest BRAIN/test_visual_primitives.py BRAIN/test_visual_macros_integration.py -q; executar regressão visual existente, build Vite e testar o chat cotidiano no Windows (onda, arco, polígono, desenho antigo, falha de orçamento, montagem assembly). Medir tokens/latência antes/depois com mesmo objetivo, qualidade, modelo e hardware. Rollback seletivo por revert dos quatro commits de código/testes desta rodada (em ordem inversa); preservar commits concorrentes.

Próximas rodadas:
- R2: gramática relacional com identidades, propriedades, proveniência, parâmetros, layout determinístico e exportação SVG. Manter geometria exata e contratos de renderização.
- R3: usar FHRR/GHRR existentes para recuperar candidatos de entidades, partes, relações, geometria e contexto. FPE para coordenadas contínuas quando validada; grafo exato para direção, incidência e evidência. Não inferir função de aparência.
- R4: mielinização: registrar receitas parametrizadas verificadas no H-MEM/P-DAG existentes, com precondições, escopo, versão, testes e invalidação. Recuperar pelo roteador atual; fallback ao professor. Medir chamadas neurais evitadas, erros de transferência, latência, bytes e generalização; comparar com baseline simbólico. Nenhuma promoção automática de código arbitrário.
- R5: gráficos interativos, simulações, geometria 3D/CAD e reconstrução por reobservação, com limites de recursos. Não confundir renderização com compreensão.

Este log descreve código e hipóteses separadamente. A publicação não equivale a aplicação local.
