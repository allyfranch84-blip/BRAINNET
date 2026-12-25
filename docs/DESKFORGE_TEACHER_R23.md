# R23 — Percepção local, verificação e residência limitada

## Evidência de partida
O operador observou a descrição da janela ChatGPT pelo DeskForge, com 30,8 s de inferência e preparação 0 s. O relato comprova resposta observada, não coordenada precisa, função do controle ou ação correta. A prévia da captura a aproximadamente 14 fps não corresponde à frequência de compreensão neural. YOLOX ainda consta não configurado na imagem.

## Alteração operacional
- Pré-carga existente do servidor permanece, sem inferência automática por quadro. Na manutenção sob demanda, o processo próprio parado fica residente por até 180 s depois da última utilização se houver 5 GiB livres; 90 s com menor margem ou modo não residente, abaixo de 3 GiB tentativa de liberar imediatamente. Se houver inferência ativa, ou slot não confirmado, não interromper. Servidor externo nunca encerrado. A próxima demanda pode exigir partida fria. Não há carregamento fracionário de pesos nem promessa de limite percentual de GPU.
- No comando manual de localização, depois de um candidato reobservado no monitor, consultar acessibilidade no ponto físico: rótulo funcional disponível, ambíguo ou não confirmado. A resposta de DeskForge continua separada da observação nativa; nenhum clique, nenhuma gravação de pixels ou texto de controles. Acessibilidade indisponível não significa que o professor errou. Teste de mover conserva apenas o cursor próprio e não aprende automaticamente.
- O aprendizado existente é `UIConceptSchemas`/FHRR: assinaturas de contornos normalizadas, regiões e conceitos, no máximo 96 episódios. Na rota situada, a localização é admitida apenas com função nativa e geometria reobservadas; três episódios e confirmação independente da próxima região habilitam tentativa leve sem DeskForge, com exploração a cada quinta consulta. A ontologia inicial cobre campos de texto, não todos os elementos de GUI. O teste manual não alimenta automaticamente esse banco; a confirmação visual não é efeito de ação.

## Próxima etapa neuro-HDC (não implementada)
Usar detecção de ícones e OCR disponíveis, UIA e características locais da região foveal para formar candidatos. Consultar DeskForge só quando não houver rótulo/localização confiável. Em laboratório local com conteúdo descartável, registrar exemplos positivos e negativos e comparar candidato leve com professor, UIA/DOM e, quando autorizado, efeito independente após gesto. Separar exemplos de treino e validação por aplicativo, tema, resolução e episódio. Começar por classificador incremental pequeno, comparar com FHRR existente antes de adicionar dependências. Só promover um modelo se reduzir custo e mantiver precisão e capacidade de abstenção no conjunto independente; revisar e versionar pesos, não instalar automaticamente. Nada de screenshots privados como dados de treino sem consentimento próprio. Para ações, revalidar alvo e efeito mesmo quando o aluno acerta.

## Teste humano
1. `/deskforge localizar monitor 1 :: campo onde digito a mensagem do ChatGPT` — candidato + função nativa quando disponível.
2. `/deskforge localizar monitor 1 :: botão que envia a mensagem` — compare coordenada com o compositor real; o estado do botão pode ser indisponível se o campo estiver vazio.
3. `/deskforge mover monitor 1 :: campo onde digito a mensagem do ChatGPT` — apenas o cursor próprio, sem clique.
4. Repita uma descrição e compare inferência, preparação e RAM. Após 3 minutos sem consulta e com slot livre, verifique `/deskforge estado`. A próxima consulta deve iniciar o servidor quando houver margem.

Testes automatizados são de contrato com fontes simuladas; não equivalem a avaliação real de UIA ou ao treino de uma rede neural.
