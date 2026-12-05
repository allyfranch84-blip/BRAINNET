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

## Integração GUI 0.2

Compile manualmente com uma toolchain Rust já instalada:

```powershell
cargo build --release --manifest-path native/code_editor/Cargo.toml
cargo test --manifest-path native/code_editor/Cargo.toml
```

Digite `/editor` na GUI. O binário usa protocolo BNEDIT1 (stdin/stdout) e somente bytes UTF-8; a ponte Python valida fonte versionada, hash, intervalo, prévia e sintaxe AST. Modelo conversacional local pode auditar ou propor substituição de um trecho de até 5000 bytes; nada é executado. Rascunhos JSON são salvos separadamente em LOCALAPPDATA/BRAINNET/Supervisao/EditorDrafts. O arquivo operacional permanece intacto. Sem binário compilado, apenas leitura e auditoria textual. Não há aplicação automática, publicação por modelo, nem API remota para editar código.
