# MEM-002 — Memória Reconstrutiva Multimodal (Chat 4)
Usuário aprovou visual, semântica, conceitual e futuramente auditiva. Incremento experimental sobre MEM-001 (c01585dd8e727b387723cb75ff00d7cd24b5080a); separado do candidato CUT-P63-01. Não altera BRAIN/, banco operacional, main, branch operacional, serviços ou GUI.

## Reutilização
- P62: remember_scene/recall_scene em moac_visual_codec.py, contornos e reobservação; abstract_drawing e match_structure já existem. Não criar codec alternativo.
- P61: Observation, Relation, Proposal e relation_vector em abstract_understanding.py; vínculos FHRR papel-valor.
- H-MEM: episódio existente, escopo de laboratório por sessão e ConceptualIndex.ingest/query/evidence. Nenhum schema paralelo. O adaptador exige nome hmem_test.db, como o codec P62; isso é guarda experimental, não autorização nem fronteira de segurança.
- Uma recuperação retorna trecho semântico atribuído ao host, relações direcionadas e polaridade, referência de origem, episódio, e opcionalmente imagem reconstruída pelo codec. Verifica identidade, contagem, digest e escopo. Propostas permanecem facts_verified=False e execution_authorized=False; consistência visual não prova equivalência ao raster original. Áudio é NOT_IMPLEMENTED. Sem preenchimento imaginativo de lacunas.

## Testes e limites
- Python/pytest isolado: 7 passaram, 1 ignorado, 0,09 s. Comando: python -m pytest -q -rs na pasta experimental. Sete casos usam doubles explícitos de H-MEM, ConceptualIndex, contratos e codec; não testam persistência real, renderização visual real ou cálculo FHRR real.
- Blobs executados e publicados conferidos: reconstructive_probe.py ef33a812c77dd774c0124c3f3879a71f0f375ad1; test_reconstructive_probe.py 2b045e7bdfa99d3f5a3a2a01a0c1472451d027e5.
- Teste integrado presente mas ignorado: hmem_engine indisponível no ambiente sem checkout (DNS GitHub indisponível). Em checkout isolado, executar a partir da raiz: PYTHONPATH=BRAIN python -m pytest -q -rs benchmarks/memory/test_reconstructive_probe.py. Exige dependências P62; testar reabertura real de SQLite e reconstrução por contornos, além da forma do vetor. Sem alegação de teste Windows, qualidade multimodal ou desempenho fim a fim.
- O recibo da aquisição ainda deve ser preservado pelo consumidor; não há busca por pista, completar fragmentos, identificação autônoma, persistência do recibo pelo Kernel, tradução entre modalidades sem supervisão ou integração cotidiana. Os trechos são recuperados, não síntese textual autônoma. Não mede generalização. O índice recebe propostas do host, não verifica a verdade do trecho.

## Próximo
Validar H-MEM real e reabertura; usar recuperação por pistas hiperdimensionais com confirmação simbólica e abstenção; depois reconstruir detalhes ausentes com proveniência explícita e separar imaginação de recordação. Reusar P62 para visual e adaptar áudio apenas quando houver representação temporal, sonora e contrato de evidência. P63/Analista/QA devem revisar o delta e critérios de promoção; MEM-001 persistência continua pendente. Nenhum delta entra no corte por presunção.
