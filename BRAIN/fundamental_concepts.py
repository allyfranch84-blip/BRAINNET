"""First teacher-authored lesson stored in the existing conceptual index."""
from moac_semantic import canonical
from moac_vehicle import definition_topic, explanation_topic

SCOPE = 'fundamentos_v8'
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
    return {'reply': f"**{roles['subject'].capitalize()}** ({roles['english_surface']}) é {roles['object']}.",
            'status':'CONCEPT_RECALLED', 'logs':[], 'dispatched':False,
            'goal_verified':False, 'facts_verified':False,
            'concept_evidence':{'reference':row['reference'], 'unit_id':row['unit_id'],
                'status':'TAUGHT_PROPOSAL', 'text':index.evidence(SCOPE,row['unit_id'])}}
