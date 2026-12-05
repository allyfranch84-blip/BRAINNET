"""Read-only projection of actual conceptual stores and RAM evidence.
Separate lexical identities by conversation and storage layer. A node is
not a claim of learning, a model output is not truth. No note content here.
"""
import hashlib
import json
from pathlib import Path

def build_graph(index,focus,scopes,*,pdag_path,active=None,all_chats=True,limit=160,public_only=False):
    from moac_conceptual_memory import normalized, PUBLIC_SCOPE
    from fundamental_concepts import SCOPE as TAUGHT_SCOPE
    if public_only:
        graph=index.graph(PUBLIC_SCOPE,limit=max(1,min(limit,160)))
        return {**graph,'scope':'semantic_public','layers':{'durable':sum(n['layer']=='durable' for n in graph['nodes']),
                'derived':sum(n['layer']=='derived' for n in graph['nodes'])},
                'diagnostics':{'scopes_scanned':0,'hmem_state':[graph['store_state']],
                               'association_source_errors':graph.get('association_source_errors',0)}}
    from semantic_concepts import registered_graph
    nodes={};edges=[];warnings=[];counts={'durable':0,'session':0,'registered':0,'abstraction':0,'derived':0}
    truncated=False;states=set();scanned=0;association_errors=0
    # Scope IDs come only from the host's live archive, never GUI input.
    chosen=list(dict.fromkeys(s for s in scopes if isinstance(s,str) and s))
    if not all_chats:chosen=[s for s in chosen if s==active]
    if active in chosen:chosen.remove(active);chosen.insert(0,active)
    truncated=len(chosen)>50
    shared_scopes={PUBLIC_SCOPE,TAUGHT_SCOPE}
    visible_scopes=[scope for scope in chosen[:50] if scope not in shared_scopes]
    if all_chats:
        visible_scopes[:0]=[PUBLIC_SCOPE,TAUGHT_SCOPE]
    for scope in visible_scopes:
        if scope not in shared_scopes:
            scanned+=1
        try:
            g=index.graph(scope,limit=max(1,min(limit,160)))
            states.add(g.get('store_state','READY'))
            association_errors+=g.get('association_source_errors',0)
            truncated=truncated or g['truncated']
            provenance=({'knowledge_origin':'TAUGHT_PROPOSAL'} if scope==TAUGHT_SCOPE else
                        {} if scope==PUBLIC_SCOPE else {'chat_scope':scope})
            for n in g['nodes']:
                nodes[n['id']]={**n,**provenance}
            for e in g['edges']:
                edges.append({**e,'layer':e.get('layer','durable'),**provenance})
        except Exception as exc:
            warnings.append('H-MEM: '+type(exc).__name__)
        try:
            rows=focus.graph_candidates(scope,limit=80) if focus and scope not in shared_scopes else ()
            def node(value):
                key='ram:'+hashlib.sha256(json.dumps([scope,normalized(value)],ensure_ascii=False).encode()).hexdigest()
                nodes.setdefault(key,{'id':key,'label':value,'kind':'concept','layer':'session',
                    'status':'SESSION_CANDIDATE','chat_scope':scope})
                return key
            for c in rows:
                rel=c.relation
                edges.append({'source':node(rel.subject),'target':node(rel.object),
                    'label':('não ' if rel.negative else '')+rel.predicate,'status':'SESSION_CANDIDATE',
                    'layer':'session','origin':c.source,'reference':c.source_url,
                    'source_label':c.source_title,'evidence':c.source_span[:480],'chat_scope':scope})
        except Exception as exc:
            warnings.append('MOAC RAM: '+type(exc).__name__)
    try:
        g=registered_graph(pdag_path)
        for n in g['nodes']:nodes[n['id']]=n
        edges.extend({**e,'layer':'abstraction'} for e in g['edges'])
        truncated=truncated or g['truncated']
    except Exception as exc:warnings.append('Registro FHRR: '+type(exc).__name__)
    # Reserve space for each layer so a large H-MEM doesn't hide the
    # registered abstractions. Count actual displayed nodes, not learning.
    selected=[]
    for layer in counts:
        group=[n for n in nodes.values() if n['layer']==layer]
        quota=125
        truncated=truncated or len(group)>quota
        selected.extend(group[:quota]);counts[layer]=min(quota,len(group))
    ids={n['id'] for n in selected}
    visible=[e for e in edges if e['source'] in ids and e['target'] in ids]
    truncated=truncated or len(visible)<len(edges) or len(visible)>1500
    snapshot=focus.snapshot() if focus else {}
    return {'nodes':selected,'edges':visible[:1500],'truncated':truncated,
        'scope':'archive' if all_chats else 'active_chat','facts_verified':False,
        'layers':counts,'diagnostics':{'scopes_scanned':scanned,'hmem_state':sorted(states),
            'pdag_file_exists':Path(pdag_path).is_file(),'warnings':list(dict.fromkeys(warnings)),
            'semantic':snapshot.get('semantic_diagnostic',{}),'session_candidates':snapshot.get('candidate_relations',0),
            'association_source_errors':association_errors,
            'durable_units_added_session':snapshot.get('counts',{}).get('durable_units_added',0),
            'facts_promoted':snapshot.get('facts_promoted',0)}}
