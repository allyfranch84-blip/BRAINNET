# P54.4B — cache seletivo do OCR foveal

Base: f692d3a2c788c8842e931da7501a852c3f3b241b; usuário informou 31 testes aprovados em 1,15 s.

A busca ativa recaptura a ROI e só reutiliza OCR quando os pixels RGB são exatamente iguais e a chave corresponde à janela, nascimento do processo, geometria, ROI, conceito, consulta e limiar de confiança. A chave usa BLAKE2b com segredo de sessão; não utiliza hash reduzido de atenção. Cache em RAM, 64 registros/30 s por padrão, configurável, desativável e limpável. Guarda somente geometria de correspondências (inclusive vazias), nunca texto OCR bruto ou imagens. Entradas de falha, OCR inválido e mudanças de contexto não são gravadas. Trocar provedor limpa cache. A consulta mantém revalidação de identidade e não autoriza ação.

Métricas novas: ocr_pixels e ocr_cache_hits. Em simulação prevista de uma ROI 320x120 idêntica, segunda busca captura 38.400 pixels, mas submete zero ao OCR; economia de chamadas não equivale a ganho de latência medido. O hash exige ler todos os pixels da ROI e a comparação é estrita (até um pixel diferente invalida). A cache não detecta função de ícones nem substitui verificação causal ou abstração conceitual. Prazo permanece cooperativo. O kernel/P55 ainda não consome automaticamente esse caminho.

Seis testes novos; revisão estática, execução local pendente. Sem captura física, atuação, mensagens reais ou movimentação de arquivos.

`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py test_spatial_concept_memory.py test_foveal_search.py`
