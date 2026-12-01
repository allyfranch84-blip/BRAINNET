# P54.4C-B — busca foveal por formas conhecidas

Base: 37fb27caf4f3ad545e42cc82f1703253ebea1311; usuário informou 43 testes aprovados em 1,69 s.

VisualAttentionManager.search_symbol_foveal reutiliza o mesmo caminho de orçamento, identidade do processo, geometria e prioridade da memória de search_text_foveal. Captura regional direta, extrai candidatos pelo detector de contornos existente e compara os recortes reconstruídos a partir da captura com ConceptCortex.rank_symbol_regions. Por padrão até 8 blocos, 307.200 pixels, 16 regiões candidatas no total e 128 protótipos por comparação. O prazo de 2 s é cooperativo, não interrompe chamadas síncronas. Nenhum OCR, UIA, DOM ou modelo generativo é chamado por este caminho. Não modifica a memória FHRR.

O resultado SHAPE_CANDIDATE é coordenada física de hipótese visual, limitada ao bloco e aos candidatos examinados. Não comprova unicidade global, função, permissão ou resultado causal. Detector existente pode perder ícones pequenos e objetos cortados; não reconhece formas inéditas sem memória. Não foi conectado automaticamente ao motor ou P55. Não houve captura ou atuação real.

Cinco testes adicionados, com FHRR real em imagens sintéticas e captura/detector simulados. Revisão estática; execução local pendente.

`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py test_spatial_concept_memory.py test_foveal_search.py test_symbol_recognition.py test_foveal_symbol_search.py`
