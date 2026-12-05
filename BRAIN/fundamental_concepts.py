"""First teacher-authored lesson stored in the existing conceptual index."""
from moac_semantic import canonical
from moac_vehicle import definition_topic, explanation_topic

SCOPE = 'fundamentos_v8'
INDUCED = 'categoria'
LESSON = (
    ('entidade', 'entity', 'algo identificado como unidade em um contexto',
     'uma célula observada', 'a palavra célula sem referente'),
    ('propriedade', 'property', 'uma característica atribuída a uma entidade',
     'a massa de um objeto', 'o objeto inteiro'),
    ('identidade', 'identity', 'o critério para reconhecer a mesma entidade em observações distintas',
     'reconhecer o mesmo documento após renomeá-lo', 'igualar documentos só pelo título'),
)


def teach(index):
    for name, english, definition, example, counterexample in LESSON:
        text = f'{name} ({english}): {definition}. Exemplo: {example}. Contraexemplo: {counterexample}.'
        index.ingest(SCOPE, kind='document', reference='codex:fundamentos-v8:1:'+name,
            label='Anotação do professor — proposta', text=text, proposals=[dict(
                kind='relation', roles={'subject':name, 'predicate':'is_a', 'object':definition,
                'english_surface':english}, gloss='', start=0, end=len(text))])


def retrieve_explanation(index, question):
    topic = definition_topic(question) or explanation_topic(question)
    if not topic:
        return None
    rows = index.query(SCOPE, canonical(topic), role='subject')
    if not rows:
        return None
    row = rows[0]
    roles = row['roles']
    if roles.get('predicate')=='has_invariants':
        return {'reply': f"**{roles['subject']}** é uma hipótese de categoria com invariantes {roles['object']}.",
                'status':'CATEGORY_RECALLED','logs':[],'dispatched':False,'facts_verified':False,
                'concept_evidence':{'unit_id':row['unit_id'],'reference':row['reference'],
                    'status':'INDUCED_HYPOTHESIS','text':index.evidence(SCOPE,row['unit_id'])}}
    return {'reply': f"**{roles['subject'].capitalize()}** ({roles['english_surface']}) é {roles['object']}.",
            'status':'CONCEPT_RECALLED', 'logs':[], 'dispatched':False,
            'goal_verified':False, 'facts_verified':False,
            'concept_evidence':{'reference':row['reference'], 'unit_id':row['unit_id'],
                'status':'TAUGHT_PROPOSAL', 'text':index.evidence(SCOPE,row['unit_id'])}}


def classify(observed, invariants):
    if any(key in observed and observed[key] != value for key, value in invariants.items()):
        return 'CONTRAEXAMPLE'
    return 'MATCH' if invariants.keys() <= observed.keys() else 'ABSTAIN'


def induce_category(index, instances):
    """Contrast exact symbolic properties without using surface identity as a feature."""
    import hashlib
    import json
    from itertools import combinations
    if not 3 <= len(instances) <= 32 or len({row['id'] for row in instances}) != len(instances):
        raise ValueError('Distinct observations required')
    properties = [set(row['properties'].items()) for row in instances]
    candidates = []
    for shared in {frozenset(a & b) for a,b in combinations(properties,2)}:
        if not shared:
            continue
        support = sum(shared <= props for props in properties)
        if 2 <= support < len(instances):
            candidates.append((support * len(shared),shared))
    if not candidates:
        return None
    best = max(score for score,_ in candidates)
    winners = [shared for score,shared in candidates if score==best]
    if len(winners)!=1:
        return None
    invariants = dict(sorted(winners[0]))
    signature = json.dumps(invariants,ensure_ascii=False,sort_keys=True)
    suffix = hashlib.sha256(signature.encode()).hexdigest()[:10].translate(
        str.maketrans('0123456789abcdef','abcdefghijklmnop'))
    name = INDUCED+' '+suffix
    text = json.dumps({'observations':instances,'invariants':invariants},ensure_ascii=False)
    index.ingest(SCOPE,kind='document',reference='experiment:induction:'+name,
        label='Hipótese induzida de observações anotadas',text=text,proposals=[dict(
            kind='relation',roles={'subject':name,'predicate':'has_invariants','object':signature},
            gloss='',start=0,end=len(text))])
    return {'name':name,'invariants':invariants,'facts_verified':False}
