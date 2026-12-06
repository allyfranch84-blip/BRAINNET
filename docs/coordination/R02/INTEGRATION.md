# R02 — integração conjunta
Base b211b60ec1063443150ff593cdfc932a46e96706. Três entregas encerradas, 10 arquivos exclusivos. PR38 (8101e11) e PR39 (ed68f22) mescladas na branch de integração. Se este relatório estiver na operacional, o corte de código foi publicado. Runtime ainda pendente.

## Incrementos e fronteiras
- Chat 1: contexto deliberativo existente compartilhado por navegador/desktop consome propostas de memória pública R01 para sujeitos já nominados, H-MEM existente, máximo duas consultas de quatro resultados. Preserva versão da mesma observação perceptiva. Sem autoridade ou nova fábrica. Não é ciclo cognitivo geral completo.
- Chat 2: H-MEM admite proposta episódica explícita vinculada a episódio existente, IDs contextuais do host, origem, polaridade e rótulos; recall mantém ambiguidade. Disponível como API, não é acionado automaticamente; falta consumidor autorizado e vínculo episódico real.
- Chat 3: adaptador percepção->recall por tipo canônico de elemento selecionado; requer observação recente e identidade revalidada independentemente. API disponível, não acionada automaticamente. Sem novo sensor ou captura.
- Decisão: preservar guardas dos Chats 2/3; não definir autorização por presunção e não forçar persistência de conteúdo privado. Nenhum banco/schema novo, alterações de GUI, permissões, processos ou supervisor.

## Validação e limites
- Revisão estática dos contratos e consumidores; base/HEAD e ausência de sobreposição confirmados. Seis blobs de código/testes conferidos idênticos às entregas.
- Chat1: 6 testes realmente executados em Linux (0,04 s) sobre recorte exato e doubles, como CHAT1.md. Chat2: 14 testes isolados reportados (0,08 s); Chat3: 8 isolados reportados (0,002 s). Não são execução de checkout conjunto, nem soma de testes de runtime.
- DNS de github.com impediu git ls-remote nesta rodada. Suíte real SQLite, regressão integral, Windows e aplicação local não executados/confirmados. O usuário autorizou publicação incremental restrita; registrar lacunas sem declarar prontidão integral.
- Reproduzir em checkout isolado: PowerShell $env:PYTHONPATH='BRAIN'; python -m pytest -q BRAIN/test_r02_shared_planning_memory.py benchmarks/memory/test_r02_episode_concepts.py BRAIN/test_perceptual_concept_bridge.py ; repetir R01 e testes de planejamento navegador/desktop. Verificar SHA e /kernel status no Windows. Não operar bancos reais durante testes.
- R03: Chat1 ampliar planejamento generalista e continuidade com GoalFrame/capacidades existentes; Chat2 abstração/associação calibrada, mantendo origem e incerteza; Chat3 percepção visual contínua leve e continuidade temporal. Não iniciar antes da confirmação.
