# P54.6A — correção conversacional e primeiro acesso prático à visão foveal

Base bb2801cf6aa59ebcf9085e6acf25b582653afcc7. Usuário informou 55 testes aprovados em 1,97 s e relatou respostas vazias no perfil mínimo.

Causa estática confirmada: conversation_prompt construía histórico mas retornava None; o retorno estava depois do return de conversation_messages. Reposicionado. _budgeted_conversation rejeita prompt ou resposta vazia e rota mínima informa tipo de erro de inferência. Não se confirmou ainda resposta do Ollama real.

Consulta /foco e frases equivalentes usa presente perceptivo, sem inferência. Catálogo/modelo/modo acessíveis também no perfil mínimo. Kernel oferece inicialização lazy de RealVisionEngine, VisualAttentionManager e SpatialConceptMemory; sem iniciar scanner nem modelo. /fovea texto HWND PID texto é rota explícita somente leitura, espera 3 s para o usuário focar a janela indicada, usa identificação do processo e busca regional com orçamento, sem clique, digitação ou envio. /checkup informa instância de atenção e memória espacial. Não integra ainda todo o fluxo causal nem captura automática, não habilita P-DAG/REM no mínimo, não altera launcher ou configuração. A busca depende de janela em foco e pode falhar com OCR frio, orçamento ou região cortada.

Cinco testes novos, revisão estática apenas; execução local pendente. Nenhuma captura física ou atuação realizada pelo autor.

`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py test_spatial_concept_memory.py test_foveal_search.py test_symbol_recognition.py test_foveal_symbol_search.py test_communication_transfer.py test_p54_runtime_readonly.py`
