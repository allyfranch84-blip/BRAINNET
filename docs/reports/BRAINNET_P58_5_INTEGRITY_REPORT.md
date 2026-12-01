# P58.5 — integridade e desacoplamento incremental

## Divergência da baseline

`01fbd74` e o HEAD atual contêm os mesmos **176 arquivos de teste**; nenhum
teste P54.6D foi removido ou ignorado. A execução anterior de 21 testes foi
apenas uma seleção estreita de quatro arquivos. A seleção ampliada de percepção
e P54.6D iniciou e atingiu 51 casos, mas permaneceu sem conclusão após 60 s;
foi interrompida como TIMEOUT de infraestrutura/testes, não convertida em PASS.

## Dependências dinâmicas

Foram identificados `importlib.util.find_spec` em `operations_status.py`,
carregamento de habilidades por `DynamicSkillLoader`, subprocessos em
`inference_backend.py`, `inference_supervisor.py`, `regression_runner.py` e
`BRAINNET.py`, além de registros em `action_registry.py` e `council/`.
Esses caminhos não foram instrumentados permanentemente; a observação está
registrada no grafo AST e deverá ser feita em subprocesso mockado numa próxima
etapa.

## Ciclo causal

O ciclo `causal_trajectory ↔ concept_cortex` ocorre por chamadas de conceitos,
trajetórias e contratos de intenção. A extração para uma interface exigiria
alterar muitos consumidores; não há evidência suficiente para uma mudança
mínima segura nesta etapa.

## Organização física

Nenhum Python ou teste foi movido. Todos os candidatos possuem imports por nome,
scripts que assumem `BRAIN` como cwd ou carregamento dinâmico. Mover agora teria
risco maior que o benefício. Os três arquivos não rastreados foram preservados.

## Verificações

- Comparação `01fbd74..HEAD`: testes preservados.
- Baseline focalizada P54.6D: 21/21 PASS.
- Seleção ampliada: TIMEOUT após progresso parcial.
- `git diff --check`: PASS.
- Nenhum serviço, atuador, banco ou modelo iniciado.
