"""Compile explicit owned-cursor clauses into a bounded typed plan.

No recursive chat dispatch, native input, invented targets, or authority from
history. Unknown non-cursor goals remain with the existing semantic planners.
"""
import re
from own_cursor import fold,own_cursor_intent
from monitor_navigation import monitor_move_intent

MAX_STEPS=8
_SPLIT=re.compile(r'\s*(?:;|\be\s+depois\b|\be\s+em\s+seguida\b|\bem\s+seguida\b|\bdepois\b|\bentao\b|\be\b)\s*')
_FIRST=re.compile(r'^(?:mova|mover|movimente|desloque|leve|posicione)\b.*\b(?:mouse|cursor|ponteiro)\b')
_BLOCK=re.compile(r'\b(?:nao|nunca|jamais|nem|evite|fisico|usuario|meu mouse|meu cursor)\b')
_DIRECTIONS=('direita','esquerda','cima','baixo','any')
_MOTION_VERBS=r'(?:mova|mover|movimente|desloque|leve|posicione)'
_SCOPE_SUFFIX=re.compile(r' (?:no windows|na area de trabalho|no desktop|no sistema|no navegador(?: interno)?|nesta aba)$')

def _step(clause,inherited_scope=None):
    target=monitor_move_intent(clause)
    if target is not None:
        return {'kind':'monitor','selector':target,'scope':'desktop'}
    move=own_cursor_intent(clause)
    if move is None and inherited_scope is not None:
        # Elided subject refers only to the cursor of the preceding clause.
        suffix=re.sub(r'^'+_MOTION_VERBS+r'\s+','',clause,count=1)
        if re.fullmatch(r'(?:para |ate |no |na )?(?:o |a )?(?:monitor|tela) (?:numero )?(?:[0-9]{1,4}|principal)',suffix):
            target=monitor_move_intent('mova seu cursor para '+suffix.removeprefix('para ').removeprefix('ate ').removeprefix('no ').removeprefix('na '))
            if target is not None:return {'kind':'monitor','selector':target,'scope':'desktop'}
        shorthand=re.fullmatch(r'(\d{1,4})(?:\s+(?:pixels?|pixeis|px))?\s+(?:para |a )?(?:a )?(direita|esquerda|cima|baixo)',suffix)
        if shorthand:suffix=f'{shorthand[1]} pixels para {shorthand[2]}'
        elif re.fullmatch(r'(?:direita|esquerda|cima|baixo)(?: \d{1,4}(?: (?:pixels?|pixeis|px))?)?',suffix):
            suffix='para '+suffix
        elif re.fullmatch(r'(?:para (?:a )?)?(?:direita|esquerda|cima|baixo) \d{1,4}',suffix):
            suffix+=' pixels'
        move=own_cursor_intent('mova seu cursor '+suffix)
    if move is None or move['gesture'] not in _DIRECTIONS:return None
    scope=move['scope']
    if scope=='auto':scope=inherited_scope or 'desktop'
    return {'kind':'move','gesture':move['gesture'],'distance':move['distance'],'scope':scope}

def compile_sequence(text):
    if not isinstance(text,str) or len(text)>600 or text.lstrip().startswith('/'):
        return None
    value=fold(text)
    if '?' in value or any(c in value for c in ('"', "'", '“','”','‘','’',':')):return None
    if not _SPLIT.search(value):return None
    clauses=_SPLIT.split(value)
    if not clauses:return None
    first=_step(clauses[0])
    if not _FIRST.match(clauses[0]) and first is None:return None
    if _BLOCK.search(value):
        return {'status':'CLARIFICATION_REQUIRED','reason':'Sequência contém negação ou referência ao cursor físico.'}
    if not 2<=len(clauses)<=MAX_STEPS or any(not c for c in clauses):
        return {'status':'CLARIFICATION_REQUIRED','reason':'A sequência deve ter de 2 a 8 etapas explícitas.'}
    if first is None:
        return None
    if first['scope']=='browser':return None
    steps=[first]
    for clause in clauses[1:]:
        step=_step(clause,steps[-1]['scope'])
        if step is None or step['scope']!='desktop':
            return {'status':'CLARIFICATION_REQUIRED','reason':'Não consegui confirmar todas as etapas do cursor próprio. Nenhuma etapa foi iniciada.'}
        steps.append(step)
    return {'status':'READY','steps':steps}

def execute_sequence(plan,run,check_active):
    if plan.get('status')!='READY':raise ValueError('Plan not ready')
    receipts=[]
    complete=0
    total=len(plan['steps'])
    for step in plan['steps']:
        try:
            check_active()
        except Exception:
            receipts.append({'status':'CANCEL_REQUESTED','reply':'Tarefa cancelada antes da próxima etapa.'})
            break
        try:
            result=run(step)
            if not isinstance(result,dict):raise TypeError('Invalid receipt')
        except Exception:
            result={'status':'EFFECT_UNVERIFIED','reply':'Não confirmei o resultado da etapa.'}
        status=result.get('status','EFFECT_UNVERIFIED')
        # An accepted input, request, partial move or ambiguous effect does not
        # authorize dependent movement. Require a factual position receipt.
        verified=status=='EFFECT_VERIFIED' and result.get('own_cursor',{}).get('window_position_verified') is True
        if status=='EFFECT_VERIFIED' and not verified:status='EFFECT_UNVERIFIED'
        receipts.append({'step':step,'status':status,'reply':result.get('reply',''),
                         'position_verified':verified})
        if not verified:break
        complete+=1
    lines=[f'Sequência: {complete}/{total} etapas integralmente verificadas.']
    lines.extend(f'{i}. {r["reply"]}' for i,r in enumerate(receipts,1))
    if complete<total:lines.append('Sequência interrompida; etapas restantes não executadas.')
    return {'status':'EFFECT_VERIFIED' if complete==total else 'PARTIAL' if complete or any(r['status']=='PARTIAL_EFFECT_VERIFIED' for r in receipts) else receipts[-1]['status'],
            'reply':'\n'.join(lines),'logs':[],'dispatched':False,
            'goal_verified':complete==total,'completed_steps':complete,'total_steps':total,
            'sequence_results':receipts}
