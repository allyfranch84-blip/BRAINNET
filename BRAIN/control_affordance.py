"""Environment-independent control concepts, grounded in native properties.

These are affordance contracts, not a dictionary of user phrases or websites.
Unknown capabilities are not treated as supported. No values are read.
"""
TARGET_ROLES=frozenset(('text_entry','button','link','selection','other'))
EDITABLE_TYPES=frozenset(('EditControl','DocumentControl','CustomControl','PaneControl'))
SELECTION_TYPES=frozenset(('TabItemControl','ComboBoxControl','CheckBoxControl','ListItemControl','TreeItemControl','RadioButtonControl'))

def text_entry_supported(row):
    if (row.get('keyboard_focusable') is not True or row.get('is_password') is not False
            or row.get('value_readonly') is True):return False
    typ=row.get('control_type',row.get('type'))
    # A standard edit exposes the input role even when a ValuePattern is
    # absent; nonstandard controls require affirmative writable evidence.
    return typ=='EditControl' or (typ in EDITABLE_TYPES and row.get('value_readonly') is False)

def roles_for(row):
    typ=row.get('control_type',row.get('type'))
    roles=['other']
    if text_entry_supported(row):roles.append('text_entry')
    if typ in ('ButtonControl','MenuItemControl'):roles.append('button')
    if typ=='HyperlinkControl':roles.append('link')
    if typ in SELECTION_TYPES:roles.append('selection')
    return roles

def matches_role(control,role):
    return role in TARGET_ROLES and role in roles_for(control)


# A role describes an affordance, not a particular product or screen position.
def functional_words(value):
    import unicodedata
    if not isinstance(value,str):return set()
    value=unicodedata.normalize('NFKD',value.casefold())
    return set(''.join(ch if ch.isalnum() else ' ' for ch in value if not unicodedata.combining(ch)).split())

def field_function(row,scene=None):
    """Project structural observations to a conservative functional hypothesis.
    The result is not proof of transmission, identity or permission to act.
    """
    if not isinstance(row,dict) or row.get('kind') not in ('text','textarea','editable','search'):
        return {'concept':'unknown','evidence':[]}
    words=functional_words(row.get('label'))|functional_words(row.get('placeholder'))
    controls=row.get('nearby_controls')
    controls=controls if isinstance(controls,list) else []
    verbs=set()
    for b in controls[:8]:
        if isinstance(b,dict) and b.get('role')=='button':verbs |= functional_words(b.get('label'))
    structure=row.get('structure')
    structure=structure if isinstance(structure,dict) else {}
    form=structure.get('form_role')
    multiple=type(structure.get('editable_count')) is int and structure['editable_count']>1
    send=bool(verbs&{'send','enviar','envie','mandar','submit'})
    conversation=bool(words&{'chat','message','mensagem','mensagens','conversation','conversa','prompt','pergunta','pergunte','peca','ask'})
    assist=bool(verbs&{'attach','anexar','anexo','microfone','microphone','voice','voz','dictate','ditar'})
    log=structure.get('conversation_log') is True
    search=(row.get('kind')=='search' or row.get('role')=='searchbox' or form=='search'
            or bool(words&{'search','buscar','busca','pesquisar','pesquisa','procurar'}))
    document=bool(words&{'document','documento','editor','article','artigo'} or verbs&{'bold','italic','negrito','italico','formatar','salvar','save'})
    contact=bool(words&{'email','e-mail','nome','name','telefone','phone','contato','contact','senha','password','subject','assunto'})
    if search:return {'concept':'search_query','evidence':['text_entry','search_semantics']}
    if document:return {'concept':'document_editor','evidence':['text_entry','document_semantics']}
    if contact or (multiple and form=='form' and not log):
        return {'concept':'form_field','evidence':['text_entry','form_context']}
    evidence=['text_entry']
    if conversation:evidence.append('message_semantics')
    if send:evidence.append('send_affordance')
    if assist:evidence.append('composition_tools')
    if log:evidence.append('conversation_log')
    if row.get('multiline') is True:evidence.append('multiline')
    chat_surface=chat_mode_evidence(scene)
    if chat_surface:evidence.append('chat_interface_context')
    # Generic send alone is insufficient; contact forms also send messages.
    if (send and (conversation or log)) or (conversation and assist and row.get('multiline') is True) or (log and assist and row.get('multiline') is True) or (chat_surface and assist) or (chat_surface and conversation and row.get('multiline') is True):
        return {'concept':'message_composer','evidence':evidence}
    return {'concept':'text_entry','evidence':evidence}

def functional_field_candidates(fields,concept,scene=None):
    if concept not in ('message_composer','search_query','document_editor','form_field') or not isinstance(fields,list) or len(fields)>32:return []
    return [row for row in fields if field_function(row,scene)['concept']==concept]


def chat_mode_evidence(scene):
    """A visible conversation-mode control plus one editable field is contextual
    evidence, never proof of a service's identity or actual message delivery."""
    if not isinstance(scene,dict) or scene.get('ok') is not True or scene.get('status')!='OBSERVED':return False
    fields=scene.get('fields')
    if not isinstance(fields,list) or len(fields)!=1:return False
    controls=scene.get('mode_controls')
    if not isinstance(controls,list):return False
    for control in controls[:80]:
        if not isinstance(control,dict):continue
        words=functional_words(control.get('label'))
        if words in ({'chat'},{'conversa'},{'conversation'},{'mensagens'},{'messages'}):
            if control.get('selected') is True or control.get('role') in ('button','tab'):return True
    return False

def interface_hypothesis(probe):
    """Transient UI scene: separate functional object, whole interface and action."""
    if not isinstance(probe,dict) or probe.get('ok') is not True or probe.get('status')!='OBSERVED':
        return {'status':'UNAVAILABLE','kind':'unknown','fields':[],'action_authorized':False}
    rows=probe.get('fields')
    if not isinstance(rows,list) or len(rows)>32:return {'status':'PARTIAL','kind':'unknown','fields':[],'action_authorized':False}
    fields=[]
    for row in rows:
        if not isinstance(row,dict):continue
        hypothesis=field_function(row,probe)
        fields.append({'id':row.get('id'),'concept':hypothesis['concept'],'evidence':hypothesis['evidence'],
                       'label':str(row.get('label') or row.get('placeholder') or '')[:100]})
    composers=[f for f in fields if f['concept']=='message_composer']
    return {'status':'OBSERVED','kind':'conversation_interface' if composers else 'interface_unclassified',
            'fields':fields,'action_authorized':False,'function_verified':False}
