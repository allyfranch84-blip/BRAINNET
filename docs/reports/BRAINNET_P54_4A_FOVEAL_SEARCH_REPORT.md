# P54.4A — busca foveal por intenção e memória

Base: 6e730e23dabdac49dfa6591bd018d387c95f70ad; usuário confirmou 26 testes em 0,96 s.

VisualAttentionManager.search_text_foveal oferece busca explícita de rótulo OCR para um conceito da ontologia. Prioriza regiões sugeridas por SpatialConceptMemory e depois percorre blocos limitados, usando capture_screen_region diretamente. Exige HWND/PID/horário de criação do processo, autorização explícita e revalida identidade/geometria antes e depois de captura/OCR. Não usa UIA, DOM, VLM ou LLM. Orçamento padrão 8 regiões, 307.200 pixels, blocos 320x120 e prazo cooperativo de 2 s (uma chamada síncrona pode ultrapassar o prazo). Não inicia ação nem guarda texto OCR.

TEXT_CANDIDATE significa apenas correspondência textual na região examinada, não unicidade global, identidade de botão, visibilidade sem oclusão ou função comprovada. Sem texto, o método não identifica ícones. Não consolida habilidades. O caminho é explícito, não conectado automaticamente ao kernel ou P55. A busca por blocos sem memória é limitada e pode perder texto cortado. Não substitui testes de generalização nem autorização para captura de dados privados.

Cinco testes simulados adicionados; execução Python pendente no ambiente local. Nenhuma captura física ou envio real foi realizado.

`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py test_spatial_concept_memory.py test_foveal_search.py`
