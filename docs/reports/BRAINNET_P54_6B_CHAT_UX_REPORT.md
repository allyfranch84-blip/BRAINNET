# P54.6B — experiência conversacional e navegação

Base ac091578cabb5aca5d6b33c2846c5622117f1c03; usuário confirmou 60 testes em 2,32 s. Ollama disponível; modelo configurado qwen2.5:1.5b, modo DEEP. Resposta histórica curta e factual incorreta. DEEP é orçamento, não troca de pesos nem garantia de exatidão.

Interface ativa: BRAINDET IU/project (não a cópia interna). Conversas salvas agora na seção expansível da barra lateral; nova conversa e abertura navegam ao chat. Copiar chat inteiro visível no cabeçalho; menu de diagnóstico e catálogo no cabeçalho. Preserva archive/persistência e RichText ReactMarkdown, sem HTML bruto nem carregamento remoto de imagens. Ajusta tipografia, largura, tabelas, código e listas. Prompt conversacional mínimo e voz recebe instruções Markdown e profundidade por esforço, com cuidado factual. Modelo explícito preservado; recomenda-se testar /modelo usar qwen3:4b-instruct ou qwen2.5:7b e comparar qualidade/latência. Não há garantia de correção factual.

/context agora inclui PID; /fovea ajuda esclarece placeholders. No histórico enviado não houve busca foveal válida, só solicitação de ajuda. Nenhuma captura física ou ação efetuada.

Dois testes Python e dois testes Node de contrato estático adicionados. Build e testes locais pendentes; layout visual não validado. Nenhum pacote novo. Main intacta.
