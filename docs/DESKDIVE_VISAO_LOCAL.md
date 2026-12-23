# Visão local com DeskDive

Integração experimental com [DeskDive f785829](https://github.com/lymvista/DeskDive/tree/f78582940922687d727d3e1aeb32cf0653a5b3db). Requer um executável local confiável compatível com `deskdive mcp --headless` e MCP 2025-06-18. A BrainNet não instala o DeskDive.

## Ativação para uma sessão

Encerre a instância anterior. No PowerShell, ajuste o caminho e inicie a BrainNet no mesmo terminal, incluindo o supervisor caso ele seja usado.

```powershell
$env:BRAINNET_DESKDIVE_EXE = 'C:\Ferramentas\DeskDive\deskdive.exe'
$env:BRAINNET_VISION_BACKEND = 'deskdive'
```

Para voltar à captura padrão, defina `$env:BRAINNET_VISION_BACKEND = 'mss'` e reinicie a partir desse terminal.

## Alcance e verificação no Windows

- Somente a prévia e a observação direta de texto e formas usam este adaptador. A prévia reutiliza um processo com meta de cinco quadros por segundo. Movimento e rastreamento continuam dependendo das análises da BrainNet. Movimentos rápidos podem escapar entre quadros.
- O cliente pede uma imagem do monitor inteiro por vez. A região marcada é recortada localmente. O adaptador usa somente a ferramenta `desktop_observe`. Aplicativo e título continuam usando as janelas do Windows. A captura de fundo independente mantém a configuração anterior.
- Com dois monitores, escolha o 1 a 480p e desenhe no Paint um retângulo preto à esquerda, um círculo azul à direita e SOL 42. Pergunte pelas formas, cores, posições e texto. Confira o indicador DeskDive e o número do quadro na resposta. Repita com outro texto no monitor 2 e verifique o isolamento.
- Marque uma região, mova uma forma e confira a percepção de movimento. Pare a prévia e confira o encerramento do processo filho MCP. Teste também a pergunta direta no chat sem prévia.
- Se o caminho for inválido, a resposta deve indicar DESKDIVE_EXE_REQUIRED. Uma resposta recusada, um monitor divergente ou um tempo excedido interrompem a leitura por essa via sem recorrer automaticamente à captura padrão.

Os testes automatizados usam um servidor substituto por pipes e não certificam a execução nativa no Windows.

## Seleção de alvos com um modelo de texto local

No mesmo PowerShell, antes de iniciar a BrainNet, informe o nome exato de um gerador local instalado no Ollama. Confira o catálogo com `/modelo listar`. Exemplo para uma instalação com esse alias local

```powershell
$env:BRAINNET_AIOS_MODEL = 'brainnet-qwen3:0.6b-q8'
```

Use a Conversa principal, fora da prévia, com o Paint visível no monitor solicitado.

```text
/aios localizar monitor 1 forma círculo azul
/aios apontar monitor 1 forma retângulo preto
/aios localizar monitor 1 texto SOL 42
```

Cada pedido inicia uma observação nova. O modo forma extrai figuras simples. O modo texto usa OCR e pode incluir rótulos privados do monitor. Use somente um servidor Ollama com modelos locais e sem encaminhamento externo. O cliente envia o alvo e até 16 descrições numeradas ao servidor de loopback. Nenhum JPEG integra o pedido de inferência. O modelo deve escolher um único índice ou zero para se abster. O limite é de uma inferência por comando, com 2048 tokens de contexto e até 96 tokens de saída.

A BrainNet verifica janela e pixels da região novamente. Apenas apontar solicita o cursor visual próprio pelo motor existente, sem clique, digitação ou movimento do mouse físico. Uma terceira leitura confere a estabilidade da região e o host informa a posição final. Uma animação ou o próprio cursor sobreposto pode impedir a confirmação. A estabilidade dos pixels não confirma a interpretação semântica. O modelo pode escolher um candidato errado. O comando não treina pesos nem arquiva quadros para treinamento.

Para testar, troque os lados das figuras e depois retire o círculo. Confira se o seletor acompanha a mudança e se abstém quando o alvo falta. Registre separadamente erros de extração, escolha e posicionamento. Use o teste de localização antes de apontar. Para desativar o seletor, remova BRAINNET_AIOS_MODEL e reinicie.
