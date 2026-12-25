"""Command descriptions only; existing bridge remains the sole dispatcher."""
COMMANDS = (
 ('Chat','/editor','Abre o editor Rust local de código versionado e propostas em revisão.','experimental','GUI; Rust compilado para prévia','sim: salvar rascunho, não aplicar código'),
 ('Chat','/fila','Abre painel local para preparar e enviar mensagens sequencialmente no chat atual.','experimental','interface GUI','sim: envio explícito da fila'),
 ('Chat','/projeto corrida | /projeto cancelar','Esclarece requisitos ou cancela o protótipo local de corrida.','experimental','Node.js para verificação','sim: arquivos de projeto'),
 ('Chat','/pesquisa wikipedia <termo>','Busca artigos na Wikipédia em português e devolve links para as fontes.','disponível','Wikipédia acessível','não para pesquisa'),
 ('Diagnóstico','/codigo mapa <arquivo.py>','Resume símbolos e dependências dos módulos locais com referências ao código.','experimental','módulos Python locais','não'),
 ('Chat','/escreva <tema>','Rascunho por seções; conclusão e retomada são parciais.','experimental','modelo conversacional','não'),
 ('Chat','/continue <id>','Retoma seções elegíveis de um rascunho.','experimental','checkpoint e modelo','não'),
 ('Chat','/copy | /copie | /copy all | /copie all | /copy tudo | /copie tudo | /copy-all | /copietudo','Copia mensagens recentes ou histórico.','experimental','área de transferência','sim: escrita'),
 ('Modelos','/modelo listar','Consulta modelos instalados no endpoint Ollama configurado.','experimental','Ollama acessível','não'),
 ('Modelos','/decider teste','Verifica se a API Decisions responde com uma classificação sintética, sem atuação.','experimental','chave OpenRouter/Decider; cota disponível','não: teste sem ação'),
 ('Modelos','/decider status','Consulta a cota gratuita da chave na API, sem inferência, sem revelar a chave.','experimental','chave OpenRouter/Decider','não: leitura de cota'),
 ('Modelos','/decider publico :: <solicitação>','Decider escolhe a rota para uma solicitação pública explícita; a execução local exige verificação.','experimental','API Decisions; cota gratuita','sim: texto público e ação solicitada'),
 ('Modelos','/modelo operar-publico <id> <escopo> :: <solicitação>','Modelo remoto opera dentro das capacidades locais públicas explicitamente solicitadas.','experimental','OpenRouter; chave; preço zero confirmado','sim'),
 ('Modelos','/modelo operar-publico-coleta <id> <escopo> :: <solicitação>','Variante pública com autorização explícita de coleta pelo provedor.','experimental','OpenRouter; chave; preço zero confirmado','sim: coleta e escopo público'),
 ('Visão','/deskforge | /deskforge estado | /deskforge iniciar','Mostra comandos, consulta estado ou prepara o servidor visual local.','experimental','DeskForge e recursos disponíveis','não para estado; inicia servidor local'),
 ('Visão','/deskforge descrever monitor <número>','Descreve o quadro atual pelo DeskForge exclusivamente.','experimental','DeskForge local; captura','não para leitura'),
 ('Visão','/deskforge localizar monitor <número> :: <alvo>','Localiza ponto candidato visual, sem clicar.','experimental','DeskForge local; captura','não para leitura'),
 ('Visão','/deskforge mover monitor <número> :: <alvo>','Move somente o cursor próprio para ponto candidato; não clica.','experimental','DeskForge local; cursor próprio','sim: movimento'),
 ('Visão','/visao continua status | /visao continua cena | /visao continua mudancas | /visao continua retomar | /visao continua parar','Consulta, retoma ou interrompe observação visual contínua.','experimental','Gênese e captura local','sim para retomar'),
 ('Visão','/visao continua iniciar <monitor> <fps> <segundos>','Inicia observação local limitada ao monitor informado.','experimental','Gênese e captura local','sim'),
 ('Memória','/memoria individual <lembrança> | /memoria coletiva <lembrança>','Admite uma lembrança no escopo informado, sem compartilhamento externo.','experimental','chat e memória local','sim: escrita'),
 ('Diagnóstico','/intencao <solicitação>','Diagnostica a intenção sem executar a ação.','experimental','modelo local','não: diagnóstico'),
 ('Modelos','/modelo gratuito listar','Verifica metadados públicos de preço zero; não confirma inferência.','experimental','OpenRouter acessível','somente leitura de catálogo'),
 ('Modelos','/modelo gratuito enviar-publico <id> :: <pergunta>','Envia só a pergunta pública explícita a OpenRouter/NVIDIA; não envia memória ou tela.','experimental','chave privada e preço zero','sim: autorização explícita por mensagem'),
 ('Modelos','/modelo usar <nome>','Seleciona modelo encontrado no catálogo para próximas inferências conversacionais.','experimental','Ollama e modelo instalado','não'),
 ('Modelos','/modo auto | /modo fast | /modo balanced | /modo deep','Define orçamento cognitivo das próximas tarefas.','disponível','configuração gravável','não'),
 ('Modelos','/modo livre | /modo padrao | /modo status','Seleciona ou consulta estilo conversacional; não altera pesos nem permissões.','experimental','configuração gravável','não'),
 ('Visão','/visao agora','Solicita descrição da tela pelo caminho visual existente.','experimental','visão, captura e modelo visual','não para leitura'),
 ('Visão','/uia scan <HWND> <PID>','Resume controles UIA de janela externa explícita; sem texto privado.','experimental','HWND/PID e UIA','não para leitura'),
 ('Controle','clique / pinte / desenhe ...','Solicita interação visual em linguagem natural; execução e verificação seguem contratos existentes.','experimental','UI-TARS e atuador','sim'),
 ('Memória','/offline <termo>','Consulta um ZIM local; com vários use /offline arquivo.zim :: termo. Fontes não verificadas.','experimental','libzim e ZIM local','não'),
 ('Memória','/offline-ref <id>','Reabre uma fonte registrada no H-Mem.','experimental','H-Mem e ZIM original','não'),
 ('Memória','/esquecer | /purge | /limpar <termo>','Remove hábitos; vazio/tudo pode apagar todos.','experimental','P-DAG','sim: escrita'),
 ('Aprendizado','/treino on | /treino start | /treinar | /iniciar treino | /treino off | /treino stop | /parar treino | /treino status | /status treino | /treinamento','Controla ou consulta o coletor existente.','experimental','harvester','sim para iniciar'),
 ('Aprendizado','/rem | /rem parar | /rem stop | /acordar | /rem status | /sono status','Solicita ciclo REM, parada ou status; ciclo pode podar dados.','experimental','REM','sim para iniciar'),
 ('Aprendizado','/certo | /correto | /perfeito','Registra reforço para tarefa anterior no P-DAG.','experimental','P-DAG e tarefa identificada','sim: escrita'),
 ('Diagnóstico','/report | /repot | /repor | /falha <motivo>','Registra relato de falha e pode alterar P-DAG.','experimental','P-DAG e caixa preta','sim: escrita'),
 ('Diagnóstico','/logs web | /log web | /historico web | /historico-web','Consulta histórico web do P-DAG.','experimental','P-DAG','não'),
 ('Diagnóstico','/help | /ajuda | /comandos | /?','Mostra este catálogo de handlers.','disponível','nenhuma','não'),
 ('Sistema','/code | /code on | /code exit | /code off','Ativa ou desativa modo de código legado.','experimental','Coder 7B para geração','sim para escrita'),
 ('Sistema','/switch mode | /modo','Alterna modo legado Trajetória/Consenso.','experimental','Kernel','não'),
 ('Chat','/resposta limite <auto|1024|4096|8192|16384>','Limite opcional de saída conversacional nesta sessão.','experimental','modelo e memória','não'),
 ('Chat','/veiculo teste limite <400-2000|auto|off>','Limita apenas o corpo dos ensaios independentes; auto = 800 caracteres, off desativa.','experimental','MOAC.V3.4B','não'),
 ('Chat','/veiculo modo <auto|llm|hibrido>','Modo automático ou ensaios independentes em mensagens comuns.','experimental','MOAC.V2','não'),
 ('Chat','/veiculo | /veiculo plano <tema> | /veiculo recuperar <conceito> | /veiculo antes <tema> | /veiculo depois | /veiculo comparar | /veiculo memoria | /veiculo status','Ensaio A/B do realizador conceitual, plano comum e cronômetro.','experimental','Ollama para plano e baseline','não'),
 ('Chat','/resposta continuar','Continua uma resposta interrompida.','experimental','contexto da conversa','não'),
 ('Criação','/visual criar <objetivo> | /visual montar <objetivo>','Cria uma cena ou composição hierárquica.','experimental','modelo local e renderer','não'),
 ('Criação','/visual monitores | /visual memoria','Mostra monitores ou métricas de memória.','experimental','telemetria local','não'),
 ('Criação','/simular workflow | /simular juros | /simular lancamento','Abre simulação interativa.','experimental','renderer','não'),
 ('Navegação','/navegador | /navegar <endereço>','Abre navegador interno ou navega.','experimental','WebView2','sim: navegação'),
 ('Navegação','/pagina abas | /pagina ler | /pagina buscar <termo>','Consulta documentos autorizados.','experimental','observação DOM','não para leitura'),
 ('Diagnóstico','/moac | /moac status','Consulta catálogo de experiências e foco cognitivo MOAC.','experimental','memória em RAM','não'),
 ('Aprendizado','/cognicao iniciar | /cognicao sair | /cognicao status','Laboratório de premissas fictícias no chat.','experimental','memória em RAM','não: premissa fictícia declarada'),
 ('Aprendizado','/falhas | /refletir','Consulta falhas ou solicita reflexão.','experimental','registro local; modelo para reflexão','não'),
 ('Aprendizado','/colaboracao <operação>','Consulta mecanismos de colaboração com instrutores.','experimental','aprendizagem diagnóstica','depende da operação'),
 ('Memória','/memory | /memory tree | /memory audit','Consulta organização e auditoria da memória.','experimental','memória local','não'),
 ('Diagnóstico','/checkup | /context | /kernel status | /inference status','Consulta diagnóstico e contexto.','experimental','kernel','não'),
 ('Modelos','/modelo auto','Seleciona modelo automaticamente.','disponível','configuração gravável','não'),
 ('Chat','/pesquisa auto ligar | /pesquisa auto desligar | /pesquisa auto status','Configura pesquisa automática.','experimental','configuração gravável','não'),
 ('Visão','/visao monitor <número> | /visao janela <nome>','Leitura de alvo visual explícito.','experimental','captura autorizada','não para leitura'),
 ('Chat','/pesquisa | /pesquisar | /pesquise | /busque | /buscar | /search <assunto>','Busca fontes em segundo plano; não confirma as afirmações.','experimental','rede DuckDuckGo','não para pesquisa'),
)

def render_help(kernel=None):
    lines=['Comandos registrados (disponibilidade externa não verificada):']
    for category in dict.fromkeys(row[0] for row in COMMANDS):
        lines.append('\n**'+category+'**')
        for cat,syntax,desc,state,deps,auth in COMMANDS:
            if cat==category:
                required = {'/visao agora':'vision', '/uia scan <HWND> <PID>':'eye',
                            'clique / pinte / desenhe ...':'ui_protocol'}.get(syntax)
                if syntax.startswith('/treino '): required = 'harvester'
                if syntax.startswith('/rem '): required = 'rem_engine'
                if syntax.startswith(('/certo ', '/esquecer ', '/logs web ')): required = 'pdag'
                if syntax.startswith('/report '): required = 'blackbox'
                if required and (kernel is None or getattr(kernel, required, None) is None):
                    state = 'indisponível'
                    deps = deps + f' (módulo {required} ausente)'
                lines.append(f'• `{syntax}` — {desc} Estado: {state}; dependências: {deps}; autorização: {auth}; uso manual.')
    return '\n'.join(lines)


CATEGORY_TERMS = {
    'Chat': 'conversa texto escrever pesquisa buscar internet',
    'Criação': 'imagem desenho desenhar gráfico diagrama ilustração criar visual',
    'Visão': 'enxergar ver tela imagem observar percepção',
    'Aprendizado': 'aprender estudar ensinar conhecimento cognição memória reflexão',
    'Memória': 'lembrar recordação recuperar conhecimento',
    'Navegação': 'internet site página navegador abrir endereço',
    'Modelos': 'llm inteligência modelo raciocínio esforço profundidade',
    'Diagnóstico': 'erro falha verificar estado status funcionamento',
    'Sistema': 'configuração modo sistema',
    'Controle': 'mouse cursor aplicativo abrir agir executar',
}
def palette_commands(kernel=None):
    """Read-only discovery, never dispatches or probes a capability."""
    import re
    rows = []
    seen = set()
    for category, syntax, description, state, deps, auth in COMMANDS:
        for item in syntax.split(' | '):
            if not item.startswith('/'):
                continue
            # Non-slash natural action aliases are documentation only.
            command = re.split(r'\s+<', item, maxsplit=1)[0].strip()
            if command in seen:
                continue
            seen.add(command)
            rows.append({'command': command, 'syntax': item, 'category': category,
                         'description': description, 'keywords': CATEGORY_TERMS.get(category, ''), 'state': state,
                         'dependencies': deps, 'authorization': auth,
                         'requires_arguments': '<' in item})
    return rows
