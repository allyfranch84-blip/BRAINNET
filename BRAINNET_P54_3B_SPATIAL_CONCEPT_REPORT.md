# P54.3B — memória espacial conceitual inicial

Base: c8d9fa2ef00554ec59ee84568ff363e53cc536d2; usuário informou 22 testes locais aprovados em 0,78 s.

A classe SpatialConceptMemory estende ui_semantic_memory.py, reutiliza a ontologia e aceita cenas registradas de UIA, DOM, OCR ou VISION. A geometria relativa à janela é lembrada por conceito e identidade do processo (inclui horário de criação). A consulta devolve regiões de busca hipotéticas para reobservação, inclusive após mudança de tamanho da janela. Não é um localizador de clique. Não guarda nomes ou texto, não chama modelos, não autoriza ação e não escreve no disco. Capacidade e validade configuráveis, 128 registros/120 s por padrão.

interpret_ui_world recebe opcionalmente uma instância de spatial_memory; o comportamento anterior é preservado quando ausente. Não há ainda conexão automática ao kernel, ao OCR foveal nem persistência entre sessões. OCR/VISION fornecem hipóteses, não verificação de função. Redimensionar pode mudar o layout de forma não proporcional. O dado lembrado exige revalidação. Não se demonstrou transferência factual de habilidades entre interfaces.

Quatro testes de regressão simulados adicionados; revisão estática, execução local pendente. Nenhum arquivo operacional movido, nenhuma captura física, nenhum atuador ou envio real.

A partir de BRAIN:
`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py test_spatial_concept_memory.py`
