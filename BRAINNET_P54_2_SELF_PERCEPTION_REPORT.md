# P54.2 — observação regional e inventário conservador

Base: 2d773efc05f31260f64d20deb72cdf7f8cc11209. Branch de revisão, sem alteração de main.

- Atenção: comparação apenas entre observações consecutivas da mesma janela, ROI, geometria e modo de captura. Resposta rate-limited não representa uma nova observação. Fallback com coordenadas físicas traduzidas para a imagem da janela.
- Organização: cache próprio fora do inventário, versão de esquema, tolerância a JSON inválido, orçamento de hash como parte da chave. Inventário interrompido não produz plano aplicável.
- Testes de regressão adicionados para essas condições.

Validação: revisão estática das alterações; os testes Python ainda precisam ser executados no ambiente local. Nenhuma captura real, atuação, movimentação de arquivos reais ou envio de mensagem foi realizado. Não há ainda retomada persistente do inventário, aprendizagem funcional entre interfaces nem memória espacial de longo prazo. Esta revisão não conclui P53/P54/P55.

Comandos a partir de BRAIN:
`python -m pytest -q test_cognitive_file_organizer.py test_foveal_attention.py test_passive_attention.py`
