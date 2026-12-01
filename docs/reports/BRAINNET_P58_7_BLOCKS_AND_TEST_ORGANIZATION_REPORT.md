# P58.7 — bloqueios e organização dos testes

## Timeout

Com `faulthandler_timeout=5`, o bloqueio foi identificado exatamente em
`test_hybrid_perception.py::test_ocr_success_never_calls_vlm`, antes do corpo
do teste, ao executar `asyncio.run()`. A pilha termina em
`socket.socketpair() → _fallback_socketpair → accept`, dentro da criação do
loop Windows. É a restrição de loopback do ambiente de testes já documentada;
não é inicialização de OCR/VLM, rede da BRAINNET ou lock do teste. Não foi
aplicado contorno global.

## Organização validada

Foi adicionada configuração central `pytest.ini` (`pythonpath = BRAIN`) e
`conftest.py` apenas para propagar esse caminho a subprocessos de testes. O
primeiro teste foi movido com `git mv` para
`tests/p54/test_p54_archive_research.py`. Antes falhava por
`ModuleNotFoundError: workspace_chat_archive`; depois passou **7/7** tanto pela
raiz quanto na worktree experimental.

## P54.6D explícita

Os 13 arquivos solicitados foram coletados. Resultado final: **13 PASS, 0
FAIL, 0 TIMEOUT**, totalizando **81 casos/subcasos** conforme os arquivos. O
`hybrid_perception` não faz parte desses 13; permanece bloqueado pelo ambiente
quando executado isoladamente.

## Interface

Build externo Vite concluído com sucesso; apenas aviso de chunk acima de 500 kB.
Nenhum serviço, banco, modelo ou atuador foi iniciado.
