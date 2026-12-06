# SEC-BROWSER-003 — fronteira de origem da MasterShell

Estado: módulo isolado para revisão, **não ativado**. Base candidato 53fb24c77627ac74fcbf18734317fa741b991ef5. PR10 congelado. ACK GUI-design na central privada. Nenhum React, CSS, layout, eventos, terminal, editor ou host existente modificado.

## Política
- Origem HTTP local exata (host e porta configurados); caminhos, query e fragmento locais permitidos.
- Bloqueio de navegação principal externa, frames, pop-ups e protocolos externos por eventos nativos.
- Desvio de origem já comprometida, instalação tardia, duplicada ou parcial: estado terminal, callback de abort exigido; nunca reabrir a mesma instância.
- Não modifica API Python existente, configurações de menus, Vite/HMR ou controle das abas nativas.

## Gate obrigatório antes de ativar
O kernel atual cria uma janela já com URL e js_api. Instalar após shown/loaded é insuficiente. P63 deve confirmar um bootstrap WebView2 inicialmente em branco e sem exposição de bridge, instalar todos os handlers no thread proprietário antes da primeira navegação, impedir outros handlers de desfazer cancelamento, autenticar o servidor local e conectar a revogação/encerramento real ao abort. Se não for possível, não expor o bridge. Verificar também origem de cada mensagem privilegiada no ingresso; não presumir que NavigationStarting basta. Revisar capacidade do PyWebView 6.2.1 e runtime efetivo Windows, incluindo frames aninhados e ordem de handlers. Preservar a API e os eventos correlacionados da GUI; qualquer mudança de contrato exige acordo.

## Limites
Não é firewall, não autentica a identidade do servidor local, não bloqueia scripts/subrecursos remotos, XSS de mesma origem ou mensagens já enfileiradas. Não prova que iframes/srcdoc estejam totalmente isolados. Não fornece CSP, autenticação de IPC nem revogação real. Pop-ups legítimos e frames de GUI devem ser avaliados. Não houve conexão de rede, execução Windows ou regressão GUI.

## Evidências
Linux Python 3.13.5, unittest: 12 testes aprovados, 0,001s; py_compile aprovado. Eventos .NET simulados por Signal e abort por Mock. Repetir em checkout isolado: python -m unittest discover -s BRAIN -p test_shell_origin_guard.py. Testar instalação antes de navegar/expor API, carregamento e streaming reais, HMR, menus/foco, editor/terminal com efeitos simulados, revogação, fonte de mensagens, abas externas intactas e falha de bootstrap. Microsoft: https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/security . Aprovação e integração exclusivas do coordenador, após revisão do designer e Analista.
