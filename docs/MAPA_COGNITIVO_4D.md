# Mapa cognitivo: navegação 3D e recorte temporal 4D

Branch isolada baseada em d470f51, não inclui commits locais do Codex até eccde9f. A integração deve ocorrer depois da publicação segura desses commits. O screenshot real mostra 26 nós/26 relações, rótulos sobrepostos e contadores zerados.

- Rotação yaw/pitch com arrasto esquerdo, roll com Shift, pan direito, zoom, vistas ortogonais e centralização.
- Rótulos com prioridade e rejeição de colisão, busca, seleção e vizinhança. Contadores calculados dos nós retornados por camada.
- 4D é um recorte cumulativo de aquisições datadas: recorded_at vem da data de registro da fonte H-MEM já existente, não da data do acontecimento observado. Registros sem data não recebem timestamps fictícios. A reconstrução de estados e revisões completas requer eventos versionados ainda ausentes neste ramo.
- Sem banco novo e sem alteração de conteúdo aprendido. Layout ilustrativo, não distância semântica.
- Teste puro: node --test "INTERFACE DE USUARIO/BRAINDET IU/project/src/components/shell/graphViewport.test.mjs". Verificar GUI real após integração com a versão local; nenhum teste Windows executado nesta publicação.
- Relato local eccde9f: transferência passiva AMBIGUOUS entre três controles, effect_verified=false, sem ativação; 20 testes + 3 subtestes aprovados. Não demonstra transferência funcional executada.
