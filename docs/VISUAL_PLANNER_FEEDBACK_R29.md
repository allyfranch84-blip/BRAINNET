# R29 — o planejador recebe a transição

Complemento solicitado durante a validação da R28: o LLM é o cérebro e deve conhecer as mudanças. O registro visual entra na trilha cognitiva em toda observação. Para sequência com próxima etapa ou efeito ainda incerto, faz uma consulta local curta ao modelo 0.6B previamente confirmado no catálogo e admitido na CPU (64 tokens, 12 s, contexto 4096). Sem fallback remoto ou para 4B. Um efeito isolado já verificado não exige outra inferência.

O prompt recebe somente estado observado, número de transições e amostras alteradas, região, confirmação do efeito e próximo objetivo. O modelo propõe procurar o próximo alvo, reobservar ou parar. A proposta não é prova nem autoridade. Se parar perante estado semanticamente incerto, não executa a próxima etapa. Antes de avançar após a inferência, recaptura a grade e exige que o estado visual não tenha mudado, e ainda exige alvo independente e atual. Se a inferência falhar, registra a falha e não eleva a evidência visual a confirmação semântica. A rota nativa planejada continua somente se a percepção e o controle forem revalidados.

O modelo recebe o recibo na mesma tarefa, sem enviar tela, dados de janela ou observação a serviços de nuvem. A telemetria indica modelo e proposta. Testes verificam o envio real ao método de inferência e impedem que o recibo seja considerado autorização.
