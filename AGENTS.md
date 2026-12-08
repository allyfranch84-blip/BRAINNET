# BRAINNET — orientações para Codex

## Leitura obrigatória — diretriz arquitetural central

- Antes de propor, modificar, testar ou avaliar qualquer parte da BRAINNET, **ler integralmente [diretriz central.md](diretriz%20central.md)**, depois este documento e [leia antes.md](leia%20antes.md). A leitura de um resumo não substitui a diretriz.
- A diretriz central define as cinco matrizes, o estado cognitivo compartilhado, o planejamento por lacunas, a divisão alma/controle/corpo, a assimilação de capacidades e os critérios obrigatórios contra teatro cognitivo. Usar esses critérios em cada entrega.
- Não confundir narrativa, telemetria, representação visual, simulação, biblioteca ou código publicado com competência operacional demonstrada. Relatar evidências, consumidor real, escopo, limitações, custos e regressões. A diretriz não amplia autoridade nem revoga as restrições de segurança abaixo.

- A seção 18 da Diretriz Central é normativa: aprendizagem contínua neuro-hiperdimensional, WAVES, criação supervisionada de especialistas e independência do corpo. Não autoriza autoimplantação, alterações de segurança ou atuação física.

## Diretórios e fontes de verdade
- Projeto executado pelo usuário: `A:\BRAINNET`.
- Raiz oficial versionada e operacional: `A:\BRAINNET`.
- `A:\BRAINNET\BRAINNET` é uma cópia Git histórica independente; não presumir que editar uma cópia altera a outra. Seu arquivamento permanece pendente de aprovação.
- Kernel: `BRAIN/BRAINNET.py`; GUI real: `INTERFACE DE USUARIO/BRAINDET IU/project/src/components/MasterShell_(1).jsx` (não `project/project`).
- Nunca sincronizar árvores inteiras nem sobrescrever arquivos operacionais sem inventário, backup e aprovação específica.

## Mudanças seguras e verificáveis
- Preferir correções mínimas nos contratos existentes em vez de novos orquestradores ou bibliotecas pesadas.
- UIA/Win32 antes de VLM; medir latência; leitura de tela não concede autorização para clicar ou digitar.
- `OBSERVED` exige evidência real. `EMPTY`, `UNAVAILABLE`, `INCONCLUSIVE`, `SIMULATED` e `GOAL_VERIFIED` são estados diferentes.
- Separar testes mockados, atuador virtual, observação real e execução física. Nunca relatar teste simulado como funcionamento físico.
- Não executar `iniciar/iniciar_aios.bat` automaticamente: ele encerra processos Ollama e inicia serviços.
- Não executar clique, teclado, drag, `taskkill`, restart de Ollama/Kernel/Vite ou captura de conteúdo privado sem autorização contextual específica.
- Não modificar `BRAIN/brainnet_config.json`, `.env`, bancos, modelos, ZIM, credenciais, logs pessoais nem dados fora do versionamento.
- Alterar apenas o necessário em branch de revisão, rodar testes focalizados e regressão segura quando possível; registrar testes ignorados e falhas de ambiente sem escondê-los.
- Não fazer push, merge na main, force push ou instalar arquivos em `A:\BRAINNET` sem autorização explícita.
- Ao concluir: indicar arquivos/linhas alterados, comandos e resultados de testes, evidência factual, limitações, risco e próximos testes manuais.

## P1 — leitura UIA
- Comando seguro `/uia scan <HWND> <PID>`: janela externa explicitamente indicada, identidade revalidada antes/depois, contagem/tipos/retângulos limitados; não exibir nomes/textos de controles por padrão.
- `/uia scan` sem alvo não deve inferir que a MasterShell ou foreground corresponde à intenção do usuário.
- A primeira leitura pode levar mais tempo por inicialização de Python; separar latência do provedor da duração total do processo.

## Preservação visual da Home (requisito do usuário)
- Nunca modificar animações, tempos, curvas, transições, partículas, iluminação dinâmica, flutuação, inclinação 3D, tipografia cinética e efeitos de hover/foco da Home sem autorização explícita. Alterações de organização devem manter os componentes animados originais e a grade, sem wrappers DOM que alterem sua geometria. Validar build e renderização antes de declarar sucesso.
