"""Conservative model capability classification; no model loading or network.

Catalog evidence wins over names except for known non-generative encoders.
An unknown role is not a verified generation capability.
"""
ENCODER_NAMES=frozenset(('all-minilm','nomic-embed-text','nomic-embed-text-v2-moe','mxbai-embed-large',
                         'bge-m3','bge-large','snowflake-arctic-embed','snowflake-arctic-embed2',
                         'embeddinggemma','qwen3-embedding',
                         'multilingual-e5-small','multilingual-e5-base','multilingual-e5-large',
                         'multilingual-e5-large-instruct'))
ENCODER_FAMILIES=frozenset(('bert','nomic-bert','modernbert','jina-bert'))
TEXT_NAMES=frozenset(('qwen2.5','qwen2.5-coder','qwen3','qwen2.5-abliterate'))

def role(name,metadata=None):
    if not isinstance(name,str) or not name.strip():return 'UNKNOWN'
    stem=name.casefold().rsplit('/',1)[-1].split(':',1)[0]
    if stem in ENCODER_NAMES:return 'EMBEDDING_ONLY'
    m=metadata if isinstance(metadata,dict) else {}
    details=m.get('details') if isinstance(m.get('details'),dict) else {}
    families=details.get('families')
    family=details.get('family')
    if isinstance(family,str) and family in ENCODER_FAMILIES or isinstance(families,list) and any(f in ENCODER_FAMILIES for f in families if isinstance(f,str)):
        return 'EMBEDDING_ONLY'
    caps=m.get('capabilities')
    if isinstance(caps,list) and caps and all(isinstance(c,str) for c in caps):
        if 'completion' in caps:return 'VISION_TEXT' if 'vision' in caps else 'TEXT_GENERATION'
        if 'embedding' in caps:return 'EMBEDDING_ONLY'
        return 'NO_COMPLETION'
    if stem in ('qwen2.5vl','qwen2.5-vl','qwen3-vl'):return 'VISION_TEXT'
    if stem in TEXT_NAMES:return 'TEXT_GENERATION'
    return 'UNKNOWN'

def generation_blocked(name,metadata=None):
    return role(name,metadata) in ('EMBEDDING_ONLY','NO_COMPLETION')

def unique_named_rows(rows, *, fallback_model=False):
    """Discard ambiguous exact identities, including malformed duplicate rows.

    Neither a capability nor a residency observation is established by
    whichever duplicate happened to arrive last. Do not infer alias equality.
    """
    if not isinstance(rows,list):
        return {}
    unique={}
    duplicate=set()
    for row in rows:
        if not isinstance(row,dict):
            continue
        name=row.get('name')
        if fallback_model and not name:
            name=row.get('model')
        if not isinstance(name,str) or not name or name!=name.strip():
            continue
        if name in unique:
            duplicate.add(name)
        unique[name]=row
    return {name:row for name,row in unique.items() if name not in duplicate}


def catalog_roles(rows):
    return {name:role(name,row) for name,row in unique_named_rows(rows).items()}



def generation_candidates(observed):
    """Existing selectors share one eligibility filter, not one effort policy.

    A role mapping retains catalog evidence; a name collection retains the
    old name-only compatibility path. UNKNOWN is not proof of capability.
    """
    if isinstance(observed,dict):
        rows=observed.items()
    elif isinstance(observed,(list,tuple,set,frozenset)):
        rows=((name,"UNKNOWN") for name in observed)
    else:
        return set()
    return {name for name,capability in rows
            if isinstance(name,str) and name and name==name.strip()
            and capability in ("TEXT_GENERATION","VISION_TEXT","UNKNOWN")
            and not generation_blocked(name)}
