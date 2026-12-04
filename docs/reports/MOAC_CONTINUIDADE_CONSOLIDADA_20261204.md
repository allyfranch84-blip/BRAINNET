# MOAC — continuidade consolidada

Branch experimental: codex/moac-consolidacao-20261204.
Primeiro checkpoint: 31724d8 (implementações experimentais acumuladas).
Resultados brutos e três arquivos preexistentes não rastreados preservados;
não foram adicionados indiscriminadamente ao Git. Nenhum push.

## Estado funcional comprovado

Controlador real: React sendCommand → PyWebView → Kernel mínimo. Tarefa,
streaming e resposta correlacionados; limite de uma requisição por controlador.
Timeout solicita parada e encerra rodada, sem repetição de execução incerta.
Resultado agora recebe sufixo UUID quando o destino já existe.

Construções bidirecionais e sete operadores: persistência integrada no índice
H-MEM de teste JÁ existente, sem novo banco:
A:\A TEMP\moac_operator_hmem_2y64fa5x\hmem_test.db.
Aquisição explícita gravou exemplos com papéis e fontes no índice. Handler
/veiculo operadores passou a reconstruir também os frames lexicais da memória,
sem ler train.json. O segundo processo iniciou SEM --teach-constructions e
interpretou três mensagens, com 114,4 / 75,0 / 82,4 ms pela GUI.
Evidência: moac_consolidated_reload_20261204.json. H-MEM experimental não deve
ser promovido para produção ou publicado. Caminho deve ser preservado localmente.

## Limitações efetivas

Fontes reais continuam com poucas relações: padrões sintéticos aprendidos não
contêm as construções dos textos de célula/átomo/algoritmo. Não se justifica
repetir extração extensa ou relaxar identidade/condições. Falta aquisição com
proposições contextuais confiáveis; HDC não preenche a informação ausente.
Rotas C/D existem, mas não demonstraram explicação rica de qualidade equivalente
ao LLM. Complemento truncado preserva blocos recuperados e retorna INCOMPLETE.
Concordância, identidade referencial e equivalência factual não são verificadas
pelas operações estruturais. Comparações anteriores permanecem como baseline;
nenhum ganho de qualidade/desempenho foi demonstrado.

Rodada curta de escrita tentada: moac_consolidated_writing_20261204.json,
GUI_NOT_READY, antes de mensagens. Não atribuir tokens, latência de resposta
ou sucesso a essa rodada. Não continuar abrindo processos para ocultar a falha.
Existem várias janelas experimentais anteriores; encerramento deve ser gracioso
pelos processos/janelas identificados, nunca por nome genérico de Python.

Regressão final focalizada: 48 PASS em 2,36 s, cobrindo aquisição, identidade,
expansão, expressão, recuperação parcial, professor e abstração. Sem build
desnecessário da GUI. Diff check aprovado.

## Retomada precisa

1. Ler este resumo e MOAC_OPERATORS_20261204.md; preservar todos os JSONs.
2. Recuperar a prontidão da GUI do processo de escrita já iniciado e verificar
   locks de arquivo de conversas, inicialização WebView e quantidade de instâncias.
3. Reutilizar ou encerrar graciosamente apenas instâncias experimentais próprias.
4. Para competência persistida, executar pelo Python VENV:
   BRAIN/moac_experiment_runner.py --scenario operators --memory
   "A:\A TEMP\moac_operator_hmem_2y64fa5x\hmem_test.db" --output <NOVO_JSON>.
   NÃO passar --teach-constructions: recarga deve depender só do H-MEM.
5. Escrever: cenário writing, novo output; registrar A direto, C memória e D
   complemento sem comparar definição de 18 palavras como igual a 800 caracteres.
6. Priorizar aquisição de papéis/condições ancorados em evidência e avaliação
   reservada nova, não novas regex de assunto ou mais operadores.

Não executar launchers destrutivos, alterar bancos operacionais, reiniciar Ollama,
fazer push, ou consolidar anotações sintéticas como fatos.
