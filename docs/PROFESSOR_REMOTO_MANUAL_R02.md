# R02 — modelos gratuitos remotos, consulta manual isolada

## Situação comprovada
A revisão experimental anterior `c4a16c9` (review/free-teacher-recovery)
continua separada da base de integração `d9ecaae`. O código anterior de
fallback para abertura de aplicativo não estava nesta base. Esta entrega
reutiliza os mesmos IDs gratuitos e a política de preço zero, isolando uma
rota manual de texto que não é o fallback motor:

- [Nemotron 3.5 Super VL (free)](https://openrouter.ai/nvidia/nemotron-3.5-super-vl:free)
- [Nemotron 3 Ultra (free)](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b:free)

Os catálogos públicos oficiais ainda listavam as duas variantes na
consulta de 24/12/2026. Disponibilidade do endpoint, validade da chave,
cotas e inferência real não comprovadas. A avaliação é sujeita a cotas e
a [política de retenção/termos](https://openrouter.ai/docs/faq) do provedor.
A rota não é um modelo local e não substitui o DeskForge.

## Utilização
1. Obtenha uma chave em https://openrouter.ai/keys numa conta para avaliação
   gratuita, sem adicionar cartões, créditos ou chaves próprias de
   provedores (BYOK). Leia os termos NVIDIA/OpenRouter antes de usar.
2. Configure `OPENROUTER_API_KEY` via variável de ambiente privada
   que o processo do Kernel herdará. Não cole a chave na BrainNet,
   no chat, em comandos gravados ou no Git.
3. No chat comum principal, menu **+ → Modelos gratuitos remotos**,
   selecione uma das duas variantes. Em “Verificar preço e configuração”
   consulte o catálogo sem enviar uma pergunta.
4. Digite uma pergunta pública no campo dedicado e autorize expressamente
   o envio desse texto. “Enviar pergunta pública uma vez” envia só aquele
   texto; a seleção remota não fica ativa em outras tarefas.
5. Alternativa por comando: `/modelo gratuito listar` ou
   `/modelo gratuito enviar-publico nvidia/nemotron-3.5-super-vl:free :: O que é RAM?`.
   O marcador enviar-publico é a declaração explícita de egressão.
6. Nenhuma captura de tela, memória, histórico, nota, arquivo,
   contexto da janela, credencial ou ferramenta é incluído. O texto
   que o operador digita precisa ser público; o filtro de credenciais
   evidentes não é um classificador de privacidade. A pergunta e resposta
   aparecem no histórico local normal do chat, não como fatos consolidados.

## Contrato
Consulta prévia ao [catálogo por ID](https://openrouter.ai/docs/api_reference/models)
sem credencial confirma o sufixo exato :free e valores de preço zero.
Apenas esse ID pode entrar no POST de conversa, com
[limite de preço zero](https://openrouter.ai/docs/guides/routing/provider-selection),
sem fallback, somente provedor NVIDIA; no máximo uma inferência de 512
tokens e 35 s sob o orçamento existente. Sem retry em erro, cota,
indisponibilidade, resposta incompleta, preço ou modelo não confirmado.
Confere modelo reportado e recibo de custo zero; não atribui veracidade ao
conteúdo. Não executa o resultado nem aciona assimilação automática. A
proteção do endpoint depende dos contratos do serviço, não constitui
garantia de faturamento externo; por isso use somente conta de avaliação,
sem BYOK ou créditos. Preços e cotas podem mudar.

## Testes
Transporte injetado simula catálogo e inferência. Cobertura de consentimento
por turno, isolamento de dados, preços desconhecidos/positivos, modelos não
permitidos, resposta de custo não confirmado, cotas e cancelamento,
telemetria e guarda de ingresso. Regressão do backend local. Nenhum
POST real, chave de usuário ou teste físico de Windows nesta revisão.
