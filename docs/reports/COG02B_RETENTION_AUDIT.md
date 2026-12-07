# COG-02b — retenção seletiva e auditoria de aprendizagem (07/12/2026)

Base operacional 4426b52ea46f84411f1c1e916b8c4abe67e721f3. Integra COG-02a e mantém WAVES/COG-00a/COG-01. Sem novos bancos, modelo, trabalhador, atuador ou alteração do esquecimento P-DAG.

## Política
A fila anterior FIFO de 12 recibos perdia materiais ancorados após conversa rotineira. Quando cheia, a política nova prioriza remover o recibo não ancorado mais antigo; novas fontes ancoradas podem substituir a fonte ancorada mais antiga quando já há pelo menos quatro. A capacidade segue 12, sem garantia de retenção indefinida. Recuperação apresenta objetivos/restrições como HISTORICAL_UNCONFIRMED, não como objetivos ativos nem autoridade. Contadores de retenção entram no recibo da tarefa.

## Medição focal real
Clone no ambiente de teste falhou por DNS. Executado Python com recorte literal da classe CognitiveContext (da declaração da classe até antes de remember_goal) conferido contra o código GitHub por checksum FNV-1a sobre codepoints 0xc80ecb9a. Sem instanciar motor, H-MEM, Ollama ou Kernel. Quatro fontes sintéticas (restrição, objetivo, evidência, hipótese), 48 interações de rotina, 104 mensagens totais contando pares usuário/IA:
- FIFO anterior simulado por deque(maxlen=12): 0/4 IDs originais retidos.
- Política nova executada: 4/4 citações originais recuperadas por consultas lexicais distintas, 12 registros, 4 ancorados, 40 substituições, zero substituição de âncora.
- 500 recuperações: mediana 1,165 ms, p95 1,991 ms (ambiente Linux do teste, não Windows do usuário).
- Escopo diferente e histórico sem fontes não recuperam evidências.
- Após 60 interações rotineiras (128 mensagens totais) as quatro fontes saíram da janela de 120 mensagens: 0/4 recuperações. A retenção dos metadados não resolve a disponibilidade de fonte. Não ocultar esse limite.
- Novo caso no runtime_selftest testa também alteração de fonte, duplicata e 48 turnos; resultado remoto ainda pendente. Suite integral não executada.

## Auditoria de aprendizagem
moac_focus mantém candidatos em RAM; apenas fontes públicas atribuíveis seguem a via durável do índice H-MEM. moac_conceptual_memory preserva fonte comprimida/hash e recuperação por sujeito/alias; BRAINNET._vehicle_chat possui rotas VEHICLE_STUDY_MEMORY e VEHICLE_STUDY_ASSOCIATION, além de recuperação pública. H-MEM preserve_episodes_to_schema mantém fontes, consolidação destrutiva está desativada. P-DAG apply_ebbinghaus_decay preserva rotas mielinizadas/permanentes e pode eliminar antigas de peso baixo. Existência dessas funções não prova retenção de conhecimento aprendido, uso independente ou generalização. Não foi medido ganho de aprendizagem persistente, nem executado benchmark de inferência operacional; fila eval_batch atual usa baseline isolado e não serve para medir H-MEM real.

## Próximas condições
1. Recuperar fonte original via arquivo do mesmo chat, com identidade estável, hash, escopo, exclusão/edição respeitados, sem duplicar texto em outro banco. Testar troca de chat/reinício e limite de retenção.
2. Objetivos confirmados e estados de conclusão no planejador (COG-03), não transformar candidato histórico em ordem.
3. Benchmark longitudinal de aprendizagem em escopo isolado: conhecimento sintético inédito, pré-teste sem memória, aquisição verificável, pós-teste sem repetir material, atraso/interferência/reinício, transferência para problema inédito, controle sem memória. Medir precisão de recuperação, uso correto, chamadas/tokens, latência, tamanho e falsos positivos. Nenhuma aprendizagem fictícia introduzida na memória operacional nesta rodada.
