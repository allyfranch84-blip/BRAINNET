# R01 — professor remoto gratuito sob demanda (experimental)

Base: `9a3bc13`. Objetivo: a BrainNet tenta localmente; somente uma falha de
interpretação anterior ao despacho torna uma consulta remota elegível; a
BrainNet continua responsável por validar, executar e verificar. Não altera
permissões, nem o mouse próprio, nem o backend local, nem cria um banco paralelo.

## Fronteira e orçamento

- Somente abertura de um aplicativo público explicitamente identificado na
  lista existente de aliases, em português. Aberturas básicas determinísticas
  (Paint, Calculadora, Bloco de Notas) continuam sem inferência.
- Se o modelo local não produzir plano executável/adequado, a proposta
  experimental usa os IDs exatos `nvidia/nemotron-3.5-super-vl:free` e
  `nvidia/nemotron-3-ultra-550b-a55b:free`, na ordem, com preço-limite zero,
  sem fallback de provedor pago, sem ferramentas externas, sem pixels ou
  contexto privado; envia apenas objetivo público normalizado.
- Nunca repetir uma operação após despacho, nem contornar ambiguidades,
  cancelamento, permissões, alvo não verificado ou erro da API. Em 401/402/403/429
  parar sem chamar outro modelo. Até duas consultas com 256 tokens cada,
  dentro do orçamento vigente, reservando tempo para a verificação local.
- O perfil padrão é local; não há chave incluída, nem ativação automática.
  A integração é para avaliação pessoal/testes, não uso de produção. Os
  endpoints gratuitos NVIDIA são ensaios limitados e registram dados; não
  enviar conteúdo confidencial. Os termos precisam ser aceitos pelo operador
  no serviço, e a franquia pode mudar. O código não contorna cotas.

## Assimilação

Somente o executor Win32 existente pode produzir o recibo. Uma janela
já aberta, um plano declarado bem-sucedido pelo professor, movimento do cursor,
falha, efeito desconhecido ou abertura de outro aplicativo não são aprendizagem.
A abertura nova exige status EFFECT_VERIFIED, despacho confirmado, identidade
de processo e janela, e correspondência do objetivo. Registra a identidade
pública e o procedimento canônico local, nunca a resposta do provedor,
coordenadas, handles ou memória do usuário. Reutiliza o SQLite e GHRR de
`experience_journal.py`; consulta somente leitura por rótulo exato, verifica
checksum e revalida o plano no pedido atual. Pode operar sem rede e sem API key
depois do aprendizado, desde que o modo experimental esteja habilitado.
Não há fine-tuning de pesos nem garantia de generalização de habilidades.

## Ativação e teste

1. Obter uma chave de teste no [OpenRouter](https://openrouter.ai/keys), sem
   ativar cobrança ou adicionar créditos. Conferir os
   [limites](https://openrouter.ai/docs/faq) e os
   [termos da avaliação NVIDIA](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf).
2. Em uma sessão do PowerShell que iniciará o Kernel de teste, definir
   `BRAINNET_FREE_TEACHER=1` e `OPENROUTER_API_KEY` como variável de ambiente
   privada. Não registrar a chave no Git, em chat, no arquivo TOML ou em logs.
   Para desativar o modo, remover `BRAINNET_FREE_TEACHER` e a chave da sessão.
3. Com um aplicativo público elegível instalado e fechado (por exemplo VLC
   ou Firefox), emitir "Abra o VLC". Se o modelo local produzir um plano válido,
   não há consulta remota: esse é o controle correto. Caso ele não produza,
   verificar a origem FREE_TEACHER e a evidência real da janela. Se for aprendido,
   fechar manualmente o aplicativo, reiniciar a BrainNet e testar "Inicie o VLC"
   sem chave e com o modo habilitado; verificar origem VERIFIED_TEACHER_MEMORY.
4. Repetir com permissão negada, objetivo composto, aplicativo ambíguo, perda
   de rede e recibo não confirmado. Não deve surgir nova lição.

Não usar Paint como prova de professor remoto: a rota direta é preferível.
Gestos/controle de GUI, desenho, tarefas compostas, visão na nuvem e alternativas
Gemini/Groq são próximas fronteiras; não foram incluídas neste incremento.
Antes de ampliar, definir verificador independente do objetivo e uma projeção
pública autorizada, e verificar as condições de uso de cada serviço. O efeito
isolado de clique/rolagem não equivale à tarefa concluída.

## Evidência de desenvolvimento

Linux: 129 testes passaram, um ignorado e 16 subtestes passaram no conjunto
`test_free_motor_teacher.py`, `test_intent_grounding.py`,
`test_experience_journal.py`, `test_inference_backend.py` e
`test_r04_motor_reobservation.py`. Inclui métodos exatos de produção
`_execute_semantic_motor` e `_run_remembered_plan` com transportes/atuadores
simulados, SQLite de teste real e recuperação após recriar a instância.
Teste real do Windows, modelos remotos, disponibilidade da chave e performance
ainda não confirmados. Não houve modificação de configuração local ou reinício.
