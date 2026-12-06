# BRAINNET — R01 / CHAT 3

- Estado: READY para integração pelo Chat 1; RUNTIME_VERIFIED pendente.
- Base comum: 8ad04257c322e3694f958f66afafa64598f7371a (confirmada nas três branches).
- Branch: round/R01/chat-3.
- Código: 210229ecf24acd222a8a55cf726c35dff8a6d5d7.
- Testes: 9d2838b52345d6ba58a01f3c15f0b6d94083c202.
- O commit deste relatório é a entrega final; o SHA é o HEAD da branch.

## Escopo e alterações
- P01/P03/P04/P10/P13: incremento de infraestrutura, não conclusão integral das tarefas.
- Reutilizado BRAIN/perceptual_present.py, já ligado ao Kernel por BRAINNET_PERCEPTUAL_PRESENT=1. Canais atuais: spatial, windows, uia. Preservados os leitores, cadências, opt-in e API snapshot().
- UIA: estado retornado pelo leitor preservado no worker; amostra no limite de 300 controles marcada PARTIAL e revalidada contra identidade/foco atuais.
- publish rejeita timestamps inválidos/não finitos e mantém rejeição de amostra fora de ordem.
- observation_receipt() fornece apenas metadados da evidência existente: schema, version, at, clock, focus_state, channels (status/version/started/ended/age_ms), action_authorized=False e requires_revalidation=True. Não captura, não faz inferência, não persiste, não autoriza ação.
- Inventário: RealVisionEngine possui MSS/ROI/OCR/VLM; PerceptionEye possui UIA; VisualAttentionManager possui atenção foveal e cache; GlobalProprioception possui topologia/cursor; AdaptiveObserver possui telemetria; AudioEar continua microfone -> reconhecimento Google -> GUI. Não duplicados nem ativados automaticamente.

## Testes
- 6/6 unittest aprovados em Linux, fixtures determinísticas. Comando: python -m unittest discover -s tests -p test_r01_perceptual_receipt.py -v.
- Limitação: acesso DNS ao raw.githubusercontent.com indisponível. Classe PerceptualPresent (7342 caracteres, FNV-1a 404750410) e arquivo de teste (3635 caracteres, FNV-1a 1348149679) copiados do conector e conferidos por comprimento/checksum; provedores nativos substituídos por stubs que falham se acionados. Não é checkout integral, nem prova de funcionamento Windows.
- Não executados: regressão integral, captura real, GUI, microfone, sensores Windows, latência real.
- Teste combinado recomendado: executar a suíte focalizada na árvore integrada; verificar os consumidores de snapshot() que tratam somente OBSERVED, pois UIA truncada agora retorna PARTIAL.

## Contratos para os outros chats
- Chat 1: se instância kernel.perceptual_present estiver ativa, ler observation_receipt() sem nova captura; caso contrário reportar sensor indisponível. Não ativar captura sem autorização. A integração do consumidor e do ciclo central pertence ao Chat 1.
- Chat 2: recibo é metadado de proveniência, não conceito, fato semântico nem admissão automática de memória. Relógio monotônico é local à sessão; não tratar como UTC nem como simultaneidade.
- Nenhuma alteração solicitada obrigatoriamente no Kernel para o merge deste incremento. Integração do consumidor pode ser feita pelo Chat 1 nesta rodada se compatível.

## Próxima rodada
- P10/P11/P13: adaptar evidência perceptiva autorizada ao contrato conceitual acordado, sem armazenar conteúdo privado por padrão; testar transferência percepção -> conceito.
- Áudio interno, eventos sonoros, vídeo e visão contínua continuam pendentes. Não há novo backend, modelo ou dependência.

## Segurança
- Nenhuma alteração no Kernel, supervisor, memória, GUI, dados locais ou branch operacional. Não houve execução física, reinício ou merge. Apenas o Chat 1 pode consolidar a rodada.
