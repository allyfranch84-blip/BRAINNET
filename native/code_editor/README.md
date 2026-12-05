# BRAINNET native code editor — core 0.1

Motor de edição transacional em Rust, sem dependências externas. Este primeiro incremento é uma biblioteca, não um editor gráfico pronto.

- Buffer UTF-8 de até 1 MiB; offsets em bytes, não índices JavaScript UTF-16.
- Revisões monotônicas por instância, prévia sem alteração e edição em lote com conteúdo original esperado.
- Operações inválidas, antigas, ambíguas ou sobrepostas são recusadas sem alterar o buffer.
- Desfazer/refazer limitados a 16 estados; preservação literal dos bytes fora das regiões editadas, inclusive CRLF.
- Sem leitura/escrita de arquivo, processos, execução de código, rede ou inferência.

Teste local, a partir da raiz oficial, com toolchain Rust já instalada:

```powershell
cargo test --manifest-path native/code_editor/Cargo.toml
```

Nenhuma instalação automática de Rust. Não introduzir outro workspace visual nem substituir a GUI existente nesta etapa.

## Integração futura

1. Expor operações tipadas de buffer à ponte local com identidade do documento e revisão; validar offsets UTF-16↔UTF-8 na fronteira da GUI.
2. Integrar uma aba Editor na MasterShell com visão de diff, seleção, undo/redo e diagnóstico.
3. Reusar code_mapper.py (AST Python, inventário de símbolos), depois adaptar parsers por linguagem. AST representa estrutura, não prova correção semântica.
4. Ligar símbolos e operações aos conceitos/competências H-MEM/P-DAG. Um modelo pequeno propõe intenção e símbolos; o editor executa operações determinísticas.
5. Salvar apenas dentro de workspace autorizado, com identidade/revisão/hash do arquivo e prévia aprovada; preservar arquivos originais, garantir rollback e impedir acesso a credenciais, configurações privadas e bancos. Testes separados da edição; execução/instalação exigem autorização própria.
6. Medir latência, bytes alterados, compilação, testes, regressões, inferências e tokens contra edição LLM direta. Não confundir alteração textual bem-sucedida com correção funcional.

O editor não deve executar automaticamente o código gerado. O Rust fornece o motor de edição; o LLM e o conhecimento conceitual continuam componentes independentes.
