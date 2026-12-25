# R27 — verificação nativa do Iniciar

Recibo real de 25/12: a tecla Windows abriu o Iniciar, mas R26 retornou GOAL_UNVERIFIED e não tentou Configurações. A causa exata ainda não foi medida na máquina do usuário. O sensor anterior dependia da classe fixa ou de igualdade direta com a janela em primeiro plano, e não declarava a ABI de todas as chamadas Win32.

- Resolve a janela raiz de foco e o processo proprietário; usa psutil se a identificação Win32 falhar.
- Declara HWND/HRESULT e demais tipos conforme [Microsoft Learn: DWM](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/nf-dwmapi-dwmgetwindowattribute).
- Só confirma uma superfície real do host do Iniciar com geometria, não minimizada, DWM não oculto e pontos internos que atingem a mesma janela raiz ([WindowFromPoint](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-windowfrompoint), [GetAncestor](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getancestor)). Não depende de resolução, posição ou classe conhecida. Janela ambígua, DWM indisponível ou oclusão não são prova de fechamento.
- Estado e evidências do sensor aparecem na resposta. Nenhum screenshot, título de outra janela, texto privado, API ou inferência adicional.
- Espera de abertura até seis segundos, isolamento de foco prolongado e temporário. A segunda etapa mantém busca UIA de alvo único, identidade atual, InvokePattern, confirmação independente de Configurações. Sem repetir entradas incertas ou substituir por atalho.
- Testes simulam classe recente, filho em foco, monitor de origem negativa, DWM oculto/erro, oclusão e continuidade dependente. Não substituem execução real do Windows de Henrique.
