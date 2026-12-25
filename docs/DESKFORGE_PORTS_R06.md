# R06 — porta local verificada e alternativa dedicada

O DeskForge continua no supervisor local existente, sem tocar a configuração
do Ollama em 11435. A porta inicial é 127.0.0.1:8080 e a única alternativa
permitida é 127.0.0.1:18080. Não há varredura de portas, download, alteração
de firewall nem encerramento de processos externos.

- Primeiro confirma catálogo de instância já em uso; a resposta deve indicar
  um único modelo DeskForge, não outro modelo nem catálogo misto. Um catálogo
  não é prova criptográfica dos pesos nem de suporte à visão.
- Se 8080 tiver catálogo não confirmado, testa conexão TCP. Conexão aceita
  indica listener; se conexão falha, distingue ECONNREFUSED/WinError 10061
  de erro desconhecido. Em seguida tenta **bind exclusivo em loopback**, sem
  ouvir conexões, fechando o socket imediatamente. Bind bem-sucedido mantém
  porta elegível; bind negado/indisponível ou não confirmado não autoriza
  partida. A ausência de listener em Get-NetTCPConnection, sozinha, não
  exclui portas reservadas por Windows.
- Se 8080 estiver indisponível, verifica apenas 18080. Se 18080 já contiver
  um servidor externo compatível, reusa-o sem adquirir sua propriedade. Se
  estiver livre para bind, o supervisor pode iniciar seu próprio filho
  após as mesmas guardas de RAM, VRAM, prazo e arquivos. Se as duas portas
  estiverem indisponíveis, registra PORT_OCCUPIED e motivo em log; nenhuma
  captura/consulta é enviada a um serviço incompatível.
- Guarda a porta efetiva no supervisor. Health, catálogo, slot, POST de
  localização, prévia, descrição de cena e manutenção ociosa reutilizam
  exatamente o transporte associado, sob o single-flight já existente.
  A porta não muda enquanto o filho próprio permanece vivo.
- O bind temporário não elimina a corrida entre sua liberação e a partida
  real. O gerenciador continua rechecando propriedade/ocupação e nunca
  mata terceiro; se detectar novo listener externo, confirma catálogo
  novamente antes de aceitá-lo. Erros de partida mantêm backoff.
- Os logs identificam endpoint, TCP CONNECTED/CONNECTION_REFUSED/
  CONNECTION_UNKNOWN e bind AVAILABLE/UNAVAILABLE, com código de erro
  quando disponível. O término normal ou ociosidade libera apenas filho
  iniciado pela BrainNet; DeskForge externo permanece intocado.

Validação em Linux: testes sintéticos de 8080 ocupado, 18080 livre,
ambas ocupadas, servidor externo compatível, reuso de 18080, encaminhamento
POST de três rotas e liberação ociosa, cancelamento entre probes,
WinError 10061, timeout de conexão com bind válido e bind negado. Não
comprova execução do Windows/RX 580 do usuário.

Teste manual: use a interface de visão, observe os logs de admissão e
endpoint retornado. Consulte `Get-NetTCPConnection -State Listen -LocalPort 8080,18080`
e `Invoke-RestMethod http://127.0.0.1:18080/v1/models` somente se 18080
foi selecionada; a porta efetiva pode legitimamente ser 8080. Não encerre
processos incompatíveis para este teste. Se não houver o modelo, conferir
os motivos de bind e as guardas de recursos.
