"""Read-only projection of actual runtime capabilities, not action authority."""
def operational_state(bridge,model=None):
    kernel=getattr(bridge,'_kernel',None)
    shell=getattr(bridge,'_window',None) is not None
    browser=getattr(bridge,'_embedded_browser',None) is not None
    def route(name):return callable(getattr(bridge,name,None))
    def sensor(name):return getattr(kernel,name,None) is not None
    vision=sensor('vision') or callable(getattr(kernel,'get_foveal_attention',None))
    def cap(method,precondition,effect):
        return {'status':('AVAILABLE_TO_REQUEST' if precondition else 'REGISTERED_PRECONDITION_MISSING') if route(method) else 'NOT_REGISTERED','effect':effect}
    caps={
        'desktop_cursor':cap('_move_desktop_cursor',shell,'Mover cursor próprio agent_0 entre monitores e posições, sem mover mouse humano'),
        'desktop_cursor_click':{'status':'NO_GENERAL_ADAPTER','effect':'Clique físico geral pelo cursor próprio não está integrado; foco UIA é distinto'},
        'desktop_control_focus':cap('_translate_desktop_goal',shell and sensor('eye'),'Localizar e dar foco a controle nativo revalidado'),
        'browser_cursor':cap('_move_browser_cursor',browser,'Mover, clicar e rolar no navegador interno, com aba/alvo observados'),
        'browser_navigation':cap('_internal_browser_command',shell,'Abrir aba, navegar e pesquisar com verificação'),
        'screen_observation':cap('_read_visible_content',sensor('perceptual_present') and vision,'Observar monitor autorizado por OCR, cor, contraste, contornos e frequências espaciais; inicialização sob demanda'),
        'screen_scene':cap('_read_semantic_screen_scene',sensor('perceptual_present'),'Descrever o quadro atual de um monitor autorizado usando o observador visual local e DeskForge, sem executar ações'),
        'interface_observation':cap('_read_contextual_browser',browser,'Observar DOM e controles da aba carregada'),
        'visual_diagram':cap('_generate_explanatory_visual',True,'Produzir diagramas e ilustrações vetoriais declarativas'),
        'observed_drawing':cap('_draw_situated_browser',browser or (sensor('perceptual_present') and vision),'Reconstruir estrutura observada da página ou amostra geométrica do monitor'),
        'video_comprehension':{'status':'NO_GENERAL_ADAPTER','effect':'No YouTube do navegador interno, Assistir e descrever permite amostrar quadros e áudio da aba ativa. Descrição e transcrição dependem de modelos locais. A amostragem não comprova compreensão geral.'},
        'visual_imagination':cap('_generate_explanatory_visual',True,'Compor representações conceituais vetoriais a partir de ideias, sem afirmar experiência subjetiva ou geração raster'),
        'own_selector':cap('_select_own_shell_option',shell,'Identificar opção de controle registrado da interface própria e verificar estado; não clique físico'),
        'image_generation':{'status':'NO_VERIFIED_PROVIDER','effect':'Geração de foto ou imagem raster por IA sem provedor verificado'},
    }
    # Same read-only proprioceptive state for intent, browser/desktop plans
    # and self inspection. Do not instantiate a registry here.
    body={'status':'UNAVAILABLE','action_authorized':False}
    registry=getattr(bridge,'_global_proprioception',None)
    if registry is None:registry=getattr(kernel,'global_proprioception',None)
    try:
        if registry is not None:
            candidate=registry.planner_hint()
            if isinstance(candidate,dict):body=candidate
    except (AttributeError,TypeError,ValueError,RuntimeError):
        pass
    from model_role import role
    return {'model':model if isinstance(model,str) and model else 'NOT_SELECTED','model_role':role(model),'host':'BRAINNET',
            'proprioception':body,
            'profile':'minimal' if getattr(kernel,'minimal_mode',False) else 'other_or_unknown',
            'capabilities':caps,'action_authorized':False,'effect_verified':False}

def model_context(bridge,model):
    s=operational_state(bridge,model)
    return ('Contexto operacional fornecido pelo Kernel, não autorização. Você é o modelo de linguagem '+s['model']+
        ' integrado ao software local BRAINNET. Ao responder pelo sistema, diferencie sua função de inferência da identidade do software e dos estados observados pelo Kernel. '
        'Diferencie capacidades mediadas pelo Kernel da capacidade desta chamada textual. '
        'Não negue capacidade registrada porque o modelo isolado não a possui; explique pré-condições. '
        'Não alegue visão, clique, desenho ou execução sem recibo observado. '
        'Se uma rota falhar, informe a falha, não uma incapacidade geral. Movimento de cursor próprio não equivale a clique. '
        'Perguntas sobre capacidades não autorizam ações. Responda a cada capacidade específica perguntada, inclusive as não demonstradas; não apenas repita o inventário.\n'+
        '\n'.join(k+': '+v['status']+' — '+v['effect'] for k,v in s['capabilities'].items())+'\n')

def capability_query(text):
    """Bounded read-only self query, never a motor trigger."""
    from intent_grounding import words
    if not isinstance(text,str) or len(text)>160:return False
    if text.strip().casefold()=='/capacidades':return True
    tokens=set(words(text))
    allowed={'quais','qual','que','o','a','as','os','sao','e','capacidade','capacidades','habilidade','habilidades',
             'recursos','ferramentas','voce','tem','possui','seu','sua','seus','suas','disponivel','disponiveis',
             'atuais','agora','consegue','pode','fazer','brainnet','do','da','de','no','na','sistema','atual'}
    return bool(tokens&{'quais','qual','que','o'} and tokens&{'voce','seu','sua','seus','suas','brainnet'}
                and tokens&{'capacidade','capacidades','habilidade','habilidades','recursos','ferramentas','fazer'}
                and tokens<=allowed)

def report(bridge,settings):
    s=operational_state(bridge,settings.get('model') if isinstance(settings,dict) else None)
    labels={'AVAILABLE_TO_REQUEST':'disponível para solicitar','REGISTERED_PRECONDITION_MISSING':'registrada; pré-condição ausente',
            'NOT_REGISTERED':'rota não registrada','NO_GENERAL_ADAPTER':'sem adaptador geral','NO_VERIFIED_PROVIDER':'sem provedor verificado'}
    lines=[('O ambiente BRAINNET tem um encoder ou modelo sem geração configurado indevidamente para conversa. Modelo configurado: ' if s['model_role'] in ('EMBEDDING_ONLY','NO_COMPLETION') else 'Sou a interface do sistema BRAINNET. O modelo é um componente de inferência. Modelo configurado: ')+s['model']+
           ('. A seleção automática pode escolher outro modelo por tarefa.' if isinstance(settings,dict) and settings.get('automatic') else '.'),
           '\nCapacidades mediadas pelo Kernel (não são ações já executadas):']
    lines.extend('- '+v['effect']+' — '+labels[v['status']]+'.' for v in s['capabilities'].values())
    return {'status':'OBSERVED','reply':'\n'.join(lines),'operational_self':s,'logs':[],'dispatched':False,'goal_verified':False}
