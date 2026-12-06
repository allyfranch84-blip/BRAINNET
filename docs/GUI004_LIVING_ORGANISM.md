# GUI-004 — Living Organism: padronização de superfícies de trabalho

Base P63 53fb24c77627ac74fcbf18734317fa741b991ef5. Direção aprovada: Home como referência protegida; minimalismo funcional, transparência, profundidade, tipografia e movimentos suaves; densidade alta apenas em instrumentação especializada.

## Auditoria estática e incremento
- workspace.css e p48.css já organizam superfícies arredondadas; p51.css reúne controles com raios 6–8px e estilos divergentes. Harmonização local de controles de chat, navegador e notas em 10px, menus de chat em 16px, acabamento discreto sem adicionar animações, blur, filtros ou painéis.
- SettingsPage: escopo próprio, campos e botões com largura natural e tema; rótulos e foco legíveis. Preservar preferências e callbacks existentes.
- NativeCodeEditor e nativeEditor.css usavam --surface não definido nos temas analisados, com fallback escuro e texto de tema claro. Usar --cell/--bg-a, --shadow, bordas consistentes. Preservar editor de código e sintaxe, alinhamento do overlay, terminal, operações, rascunhos e auditoria. Terminal recebe classe local para manter contraste dos controles escuros.
- Foco visível em controles de teclado; regra forced-colors para workspaces, sem redefinir estilos globais. Não modificar Home, MasterShell JSX, geometria do WebView2, dock, hotbar, contratos, temas originais, ou código de autoridade.
- Nenhuma nova biblioteca, imagem, fonte ou animação. O restante da padronização (incluindo grafo, telemetria e tipografia detalhada) depende de avaliação visual.

## Evidência e limites
16 verificações estáticas/numéricas executadas no runtime JavaScript isolado durante autoria:
- original p51 unchanged prefix
- no direct Home selector
- no native slot selector
- no dock selector
- no new animation
- settings class only
- terminal class only
- editor visual substitutions reversible
- obsolete token removed
- terminal select palette explicit
- theme tokens exist
- forced colors
- no layout geometry native
- no new runtime dependencies
- terminal select estimated contrast >=4.5
- light editor estimated contrast improves >=4.5

Contraste estimado WCAG por cores planas: texto do tema Claro original sobre fallback antigo 1.06:1, sobre --cell composto (88% branco sobre --bg-b) 17.17:1; texto do select PowerShell 11.99:1. Não é medição de pixels, contraste de todos os estados ou certificação de acessibilidade. Build, render React/Windows, foco real e verificação gráfica dos dez temas ainda pendentes. Validar teclado, zoom, menus, tema Claro/Neural, contraste, editor e terminal, navegação/área nativa e Home sem regressão. Nenhum merge, restart ou implantação. Branch independente; não ampliar CUT-P63-01 sem decisão P63.
