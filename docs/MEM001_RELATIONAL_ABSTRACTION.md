# MEM-001 — Chat 4: abstração e metaconceitos
Base: 084b887f3653349b782d9b2095481dde2bad9c92. Escopo experimental; nenhuma mudança de contrato/runtime.
## Implementação e evidência
- `benchmarks/memory/relational_probe.py`: assinatura canônica de grafos direcionados e tipados de até seis nós, proposição de analogia com referências a duas fontes, sem confirmar identidade, verdade ou autorização. Complexidade fatorial limitada; não é método para grafos grandes nem inferência automática de tipos.
- `teach(index)`: dez relações de professor propostas, inclusive sobre tipos de relação, com escopo experimental e evidência textual. Usa o contrato ingest do ConceptualIndex existente; nenhuma nova base ou tabela. Não foi chamado em banco real. Não promove dados sintéticos.
- Linux isolado, Python: `python benchmarks/memory/relational_probe.py`. Seis casos anotados passaram (3 positivos, 3 negativos); duas guardas passaram. Maior latência observada em seis comparações: 0,039724 ms (grafos de 3 nós; não é p95 nem custo fim a fim). Sem LLM. Blob executado e publicado: 3e5d8b291f36fc6ec7cceac570af6be88e6c1dee.
- Não mede extração de grafos a partir de texto/visão, semântica autônoma, recuperação persistente, aprendizagem real, impacto na GUI ou comparação com LLM. Exemplos e tipos foram anotados pelo autor, sem holdout independente.
## Próxima validação
1. Testar teach com ConceptualIndex em SQLite temporário, conferir contagem, idempotência, proveniência, isolamento de escopos e reabertura; não escrever memória operacional.
2. Comparar recuperação estrutural parcial, desambiguação e abstenção em grafos inéditos anotados independentemente. Incluir relações sobre relações, inversão, negação, causalidade/correlação e conflitos. Avaliar custos e erros de extração.
3. P63/teacher/governance/QA: revisar consumidores e esquema de identidade de conceitos; integrar via H-MEM existente somente após validação. Não ativar REM/consolidação destrutiva. GOV-002: APPROVE da estratégia incremental, não de implantação.
