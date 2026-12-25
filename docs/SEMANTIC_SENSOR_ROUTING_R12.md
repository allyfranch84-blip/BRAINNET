# R12 — Seleção semântica do consumidor visual

## Defeito observado
“descreva o que está no monitor 1?” não pertence ao conjunto de atalhos exatos e chegou ao tradutor geral. O recibo do usuário registrou INFERENCE_INVALIDRESPONSE no Qwen3.5 0.8B depois de 20,8 s. Mesmo uma resposta válida `observe` era consumida exclusivamente pela leitura de página web. Portanto, havia dois gargalos independentes: transporte/saída do tradutor e ausência de um contrato semântico de observação física.

## Alteração
- Os atalhos determinísticos existentes não foram ampliados. O mesmo tradutor geral agora escolhe `observe_screen` (quadro físico) ou `observe` (página web). A seleção por significado é feita pelo modelo, não por correspondência de frase. A referência literal ao sensor é validada separadamente; números inventados, alvos concorrentes e negação não ampliam a autoridade.
- O consumidor tipado usa diretamente `observe_screen_scene`, igual ao atalho anterior: orçamento, foco, geometria, DeskForge, proteção de RAM, política de captura e fallback visual já existentes. Não gera um comando de texto sintético nem pesquisa na web.
- A tradução compacta usa Ollama /api/chat, uma resposta JSON completa sem streaming, até 128 tokens e 4096 de contexto; thinking desativado nos aliases híbridos conhecidos. A inferência real continua identificada no registro operacional. O erro original não permite provar se foi streaming, thinking ou outra falha de transporte.
- Uma saída inválida permite uma única recuperação informativa, dentro do orçamento e com prompt menor. Em seleção automática, prefere outro modelo local pequeno distinto se houver. Não escalona automaticamente para 4B nem para nuvem, não reinicia serviço e não despacha ação após proposta inválida.
- Não foi implementado um planejador universal: outros objetivos operacionais ainda têm adaptadores e contratos próprios. A expansão deve adicionar consumidores tipados e avaliação real, não sinônimos de frases.

## Validação
Os testes exercitam frases fora do atalho existente, validação de argumentos, encaminhamento ao observador existente, formato HTTP e recuperação segura. São verificações de contrato com inferência mockada; não provam que um modelo 0.8B real sempre seleciona a capacidade certa. Validar o enunciado original e paráfrases inéditas na GUI Windows, registrar modelo, etapa, resultado e latência. Nenhuma captura, clique ou verificação física nesta CI.
