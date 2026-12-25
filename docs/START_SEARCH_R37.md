# R37 — estabilização e visão alternativa da pesquisa

Recibo real R36: LLm escolheu open_application, abriu Iniciar e digitou a busca. A UIA trouxe seis controles e zero alvos, portanto Enter não foi enviado. A causa exata dessa árvore curta no PC permanece não comprovada.

- Aguarda o período de atualização da busca (intervalos de 120 ms injetando texto, aproximadamente 1,1 s antes da observação, 450 ms entre quadros da verificação visual). Mantém isolamento temporário de foco e espera real de janela após a ação.
- Enumera superfícies visíveis e expostas do shell, inclusive SearchHost separado do wrapper em foco. Percorre intermediários offscreen sem considerá-los acionáveis. WebView incorporada só é elegível no HWND real do shell; a janela e o ponto são revalidados.
- Se a UIA não identifica o alvo, faz uma observação OCR local na região real da pesquisa. Exige nome literal sob Melhor correspondência, categoria Aplicativo, ausência de marca web na região, foco de busca ou query visível e mesmo estado de teclado pós-digitação, propriedade física do shell e igualdade dos pixels do alvo em dois quadros. Somente então envia Enter uma vez; se incerto, informa a causa sem ação adicional. Sem inferência remota, screenshot persistido ou coordenadas fixas.
- Depois verifica a janela/processo como nas versões anteriores. Contagem de superfícies e resultado OCR no recibo. Testes simulados de árvore parcial, wrapper invisível, OCR estável versus alterado e foco de teclado; efeito real depende do PC.
