# P54.4C-A — reconhecimento associativo de símbolos

Base: 0e9376a00302f815ccb6f2362a79aa2e82c342fd. O usuário informou 37 testes locais aprovados em 1,21 s.

Reutiliza ConceptCortex.hash_visual_para_fhrr e o banco de cleanup FHRR existente. rank_cleanup_prefix consulta apenas uma quantidade limitada de exemplares recentes de um namespace, preservando a associação chave/linha após a rotação do buffer. rank_symbol_regions compara recortes já disponíveis com exemplares FORMA_*; rejeita recortes uniformes, nomes parciais e concorrência ambígua entre rótulos ou regiões. O retorno SHAPE_CANDIDATE é uma hipótese em coordenadas locais, não identificação de função, localização física autorizada ou comprovação de objetivo. Não executa OCR, modelos, atuadores ou aprendizagem.

Limitações: a assinatura existente repete 64 bits dHash, pode confundir formas diferentes; os exemplares legados são registrados por mudança visual (lambda_obs/NCD), não necessariamente objetivo verificado. Não foi alterada a aprendizagem legada nem conectado o novo caminho ao motor, captura ativa ou kernel. Não há ainda reconhecimento de formas inéditas, composição relacional ou demonstração factual entre interfaces. Limite de busca por padrão 16 regiões e 128 exemplares; limiares experimentais não calibrados.

Seis testes novos; revisão estática apenas, execução Python local pendente. Nenhuma captura física, envio ou movimentação real.

`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py test_spatial_concept_memory.py test_foveal_search.py test_symbol_recognition.py`
