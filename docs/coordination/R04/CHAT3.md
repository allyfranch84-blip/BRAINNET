# BRAINNET — R04 / CHAT 3

Estado: READY para revisão/consolidação do incremento; P05/P07/P08/P20 parcialmente atendidos; P06 pendente; não RUNTIME_VERIFIED.
Base comum: 81eec6075c4dec8e935362404403932b72fe0dc2.
Branch: round/R04/chat-3. Código e testes: c7b5fb36e396d5aac86f6017fcd2f4bccf2690ca e d795572540d092d82614096ef01d27b9e2ac9706. HEAD final inclui este log.

## Alterações
- BRAIN/audio_perception.py: observe_system_audio(*, authorized, backend=None, clock=time.monotonic, sleep=time.sleep), amostra de aproximadamente 100 ms de PCM16 do mix de saída padrão WASAPI, sem fallback de microfone. pcm16_metrics calcula RMS, pico, fração de clipping e duração.
- Backend opcional PyAudioWPatch (pyaudiowpatch), importação tardia, sem instalação automática ou mudança de requirements. API verificada em https://github.com/s0d3s/PyAudioWPatch/blob/master/examples/pawp_another_record_wasapi_loopback.py e https://pypi.org/project/PyAudioWPatch/. Compatibilidade do dispositivo e biblioteca no Windows real não validada.
- Predicado de autorização vivo do host deve permitir explicitamente a captura do MIX GLOBAL do dispositivo, não somente um aplicativo. Verificado antes de abrir, durante polling, antes/depois da leitura e após fechamento; negação descarta resultados. Polling limitado a 50 tentativas/0,5 s; não é deadline rígido para chamadas nativas open/read/close. Sem worker, LLM, STT, gravação de arquivo, envio de áudio, memória persistente ou retorno PCM. Não confundir NO_DATA com silêncio medido.
- Relógio monotônico: started/ended descrevem intervalo de polling/leitura do host, não timestamps de hardware nem alinhamento audiovisual real.
- Suspeita inicial de TypeError por expansão de dicionário em visual_temporal.py estava incorreta: Python permite sobrescrita de chave por **extra. Alteração revertida no commit e05e3ab52c194cf3e541f7e512f8a6657f194b15; blob original 7bfa4734ee8c54bb171319efc706d5e6c59e9314 restaurado. Nenhuma mudança líquida na visão.

## Testes
- 8/8 unittest realmente executados em Linux nesta sessão (0,063 s) sobre arquivos completos: PCM sintético e MagicMock para backend nativo. Hashes git hash-object conferidos idênticos aos blobs publicados: audio_perception.py 7cfc0938db2c1f1f52109aeb39dd28a8ba8ec6a3; test_audio_perception.py 7dc32a469ef89819a3eee86ae0abfef1e30c887b.
- Cobertura: autorização negada sem abrir backend, silêncio, RMS/pico, ausência de dados, revogação durante leitura, rejeição de dispositivo não loopback, amostra incompleta/falha e PCM inválido.
- Executar em checkout isolado: python -m unittest discover -s BRAIN -p test_audio_perception.py -v.
- Não executados: backend WASAPI real, instalação PyAudioWPatch, captura física, Kernel/GUI, testes integrados, regressão integral, carga/latência real. Nenhum áudio real capturado.

## Integração e limites
- Chat1: API disponível mas inativa. Somente consumidor explicitamente autorizado para mix global pode invocar com predicado confiável; não aceitar booleano de texto/GUI como autoridade, não bloquear loop principal, não iniciar captura periódica sem orçamento/cancelamento e consentimento específicos. Ausência de backend é BACKEND_UNAVAILABLE; não instalar automaticamente.
- Chat2: recibo é evidência numérica do sinal, não fala, identidade sonora, semântica, conceito ou episódio admitido. Sem escrita automática. Preservar origem/relógio local.
- Não alterar AudioEar de comandos por microfone, Kernel, supervisor, GUI, memória ou operacional; sem reinício. P06/STT, classificação de eventos, captura contínua e isolamento por aplicação ainda pendentes.
- R05: fusão temporal experimental das evidências visuais/auditivas já autorizadas, distinguindo janela de leitura de tempo real do dispositivo; não presumir sincronização nem identidade de evento. Chat1 coordena corte.
