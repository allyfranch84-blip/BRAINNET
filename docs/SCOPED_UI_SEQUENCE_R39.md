# R39 — janela e plano de interface

Evidência do Windows: o usuário confirmou a abertura física da Calculadora na R38; recibo OPEN_BUTTON_INVOKED seguido por APP_WINDOW_UNCONFIRMED. A execução não comprovou que a janela permanecia em primeiro plano. A tarefa seguinte com aritmética não produziu uma rota operacional.

## Mudanças

- Identidade de aplicativo combina processo observado, nome canônico e metadados locais; uma falha de acesso ao caminho não invalida uma identidade obtida por outro canal. Frames UWP são vinculados ao processo filho real. Após um único lançamento, uma janela nova, visível, não cloaked, unicamente vinculada e reobservada pode confirmar a abertura mesmo sem foco permanente. Janelas já abertas não são confundidas com novas.
- Escopo de aplicativo explicitamente nomeado recupera botões UIA atuais, sem inferir a ação por verbos de cálculo ou coordenadas. O LLM local escolhe índices de até oito botões, com saída estruturada curta, e o atuador existente invoca um botão por vez e reobserva a interface. A ação seguinte exige o mesmo contexto, objeto e autoridade. Não injeta mouse físico, não repete entrada incerta, não envia o conteúdo da interface à nuvem. É uma primeira rota de composição de controles; não cobre aplicativos que não expõem controles, digitação ou operações destrutivas/externas.
- O plano de abrir o menu usando mouse/cursor seleciona a modalidade de botão, não duas aberturas. O cursor próprio é posicionado no botão revalidado e a ativação é feita pelo padrão nativo.
- A mudança visual/UIA é registrada como observação, não como verificação semântica. Uma expectativa textual só é comparada com um rótulo de resultado efetivamente alterado; não há aprendizagem automática de um plano não verificado.

## Teste real pendente

1. Fechar a Calculadora, pedir para abrir e confirmar APP_WINDOW_VERIFIED.
2. Na calculadora, pedir 2 x 2. Inspecionar a sequência real, cada mudança e resultado.
3. Solicitar abertura do menu com mouse/cursor. Verificar cursor próprio e menu.
4. Repetir com outro aplicativo que exponha botões nativos. Nenhum teste simulado prova atuação real.
