# R01 — critérios de fechamento da versão única
Estado: candidato de revisão, não implantação. Base verde 08f219df92e45a9259d31883883330ddad3645c0; entrega Chat 2 3fd8539bb56bd2c036c059a9416eeb343374a834 incorporada na revisão posterior. A branch operacional permanece 6ee91172406afc493346755c83ec91177e5f179f até autorização de promoção. Consulte HEAD real, não presuma que o PC está atualizado.

## Portões da integração
1. Código: todos os commits READY dos chats contidos na revisão; preservar histórico e evidências negativas. Conferir ancestry e diffs, evitar force push.
2. Regressão: CI cumulativa verde em Windows/Linux/GUI no SHA exato, incluindo equivalência dos histogramas. Conferir escopo e impacto dos arquivos novos, importações, flags opt-in, dependências e workflows. Não usar testes de laboratório como aprovação de capacidade operacional.
3. Promoção: revisão do diff operacional→candidato; preservar defaults, contratos, autoridade, memória e perfil mínimo. Confirmar autorização explícita do operador. Só então fast-forward se a operacional for ancestral e HEADs ainda corresponderem. Sem habilitar experimentos rejeitados, sem reiniciar serviços.
4. Instalação local: inventário, árvore limpa e backup consistente, verificar SHA local, dependências e smoke em ambiente autorizado; atualização/restart apenas conforme autorização própria. Verificar funcionamento, memória preservada e fallback, registrar rollback. Não confundir GitHub com computador.
5. Encerramento R01: registrar SHA promovido, testes e bloqueios de capacidade. Uma versão de código pode conter laboratórios desativados; não exigir comprovação de todo programa HN/AE para consolidar o código. Se algum risco impede promoção completa, separar alteração segura comprovada sem descartar o histórico.

## Capacidades ainda não prontas para habilitação
- S01: 4× e qualidade de geração de 4000 tokens não demonstradas; piloto hospedado curto não substitui comparação 7B local.
- S02: corpus documental/real limitado; excesso e falsos aceites persistem. Não substituir rota normal.
- HN02 protótipos: evidência pequena com E5; HN03 sem ganho em teste, HN05a fase sem ganho; não promover plasticidade/WAVES como superiores.
- K05c detector: compatibilidade hospedada limitada, avaliação anotada independente pendente. K05d associação visual permanece laboratório; cascata rejeitada. K05d.9 otimiza representação equivalente, não concede autoridade nem demonstra precisão visual.
- S03–S07, HN06–09 e AE: consumidores, persistência, REM, transferência, autonomia, qualidade de ponta a ponta e recursos do PC pendentes.
- Roteamento e integração real com Kernel/H-MEM/MCOA requerem tarefas verificáveis, testes independentes, acordo dos donos dos contratos e aprovação. Não bloquear a unificação segura de arquivos por objetivos futuros, nem confundir unificação com implementação desses objetivos.

K05d.10 integrada: reuso intrachamada de descritores idênticos, cinco testes adicionais; confirmar equivalência e ausência de efeitos operacionais na CI. Chat 2 solicitou congelamento da R01; não acumular novos experimentos antes da decisão de promoção.
