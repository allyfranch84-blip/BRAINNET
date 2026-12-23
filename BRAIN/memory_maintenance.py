"""Bounded public H-MEM maintenance. Derived links are candidates, not facts.

No private scopes, LLM calls, actuator, source deletion or vector mutation.
Only the explicitly started host worker may write derived references.
"""
import json
import sqlite3
from contextlib import closing
from moac_conceptual_memory import PUBLIC_SCOPE, _source_text, normalized, _json, _sha, _unit
from moac_semantic import PUBLIC_URL, public_value_kind, PUBLIC_QUALIFIED

MAX_LINKS=4096
TABLE="hmem_public_derived_links"
SCHEMA="""CREATE TABLE IF NOT EXISTS hmem_public_derived_links (
 scope TEXT NOT NULL CHECK(scope='semantic-public'), key TEXT NOT NULL,
 left_unit TEXT NOT NULL, right_unit TEXT NOT NULL,
 PRIMARY KEY(scope,key),
 FOREIGN KEY(scope,left_unit) REFERENCES hmem_concept_units(scope,unit_id) ON DELETE CASCADE,
 FOREIGN KEY(scope,right_unit) REFERENCES hmem_concept_units(scope,unit_id) ON DELETE CASCADE
)"""
FIELDS="""u.unit_id,u.roles,u.start,u.end,s.source_id,s.reference,s.label,u.gloss,u.kind,
 s.compressed,s.digest,s.chars,s.raw_bytes"""
JOIN=""" FROM hmem_concept_units u JOIN hmem_concept_sources s
 ON u.scope=s.scope AND u.source_id=s.source_id
 WHERE u.scope=? AND u.kind IN ('relation','state') AND s.kind='public' """
ROLES={'has_part','has_function','is_a','part_of','enables','causes'}
FACETS={'domain','function','structure','mechanism','property','participant','condition','effect','definition'}


def _row(raw):
    if not raw:return None
    uid,roles,start,end,sid,url,label,gloss,kind,blob,digest,chars,nbytes=raw
    roles=json.loads(roles)
    if not isinstance(roles,dict):return None
    if kind=='state' and roles.get('state')=='public_study_proposal' and roles.get('facet') in FACETS:
        s,p,o=roles.get('entity'),'facet:'+roles['facet'],roles.get('value')
    elif kind=='relation':
        s,p,o=(roles.get(k) for k in ('subject','predicate','object'))
    else:return None
    from moac_semantic import canonical
    if ((p not in ROLES and p not in {'facet:'+v for v in FACETS}) or roles.get('polarity','positive')!='positive'
            or roles.get('qualifier') or not PUBLIC_URL.fullmatch(url)
            or not all(isinstance(v,str) and 0<len(v)<=256 and normalized(v)==v for v in (s,o))
            or s==o or canonical(label)!=canonical(s)):
        return None
    body=_source_text(blob,digest,chars,nbytes)
    unit=_unit(dict(kind=kind,roles=roles,gloss=gloss,start=start,end=end),body)
    if sid!=_sha(_json(['public',url,digest])) or uid!=_sha(_json([sid,unit])):return None
    span=body[start:end]
    if public_value_kind(p,o)=='description' or PUBLIC_QUALIFIED.search(span):return None
    return dict(uid=uid,sid=sid,s=s,p=p,o=o,url=url,label=label,evidence=span)


def _key(a,b):
    if (not a or not b or a['sid']==b['sid'] or a['s']==b['s']
            or a['p']!=b['p'] or a['o']!=b['o']):return None
    return _sha(_json([sorted((a['sid'],b['sid'])),a['p'],a['o']]))


def _experiment(a,b):
    """A proposed transfer of a component/mechanism to a different purpose.

    No claim that it works: the two independent source premises only
    nominate a discriminating question. Distinct literal subjects and
    objects are required, but semantic distance is not established.
    """
    if not a or not b or a['sid']==b['sid'] or a['s']==b['s'] or a['o']==b['o']:return None
    parts={'has_part','facet:structure','facet:mechanism'}
    purposes={'has_function','enables','facet:function'}
    if b['p'] in parts and a['p'] in purposes:a,b=b,a
    if a['p'] not in parts or b['p'] not in purposes:return None
    # Exclude self-references and lexical overlaps in the two components.
    if set(a['o'].split()) & set(b['o'].split()):return None
    key=_sha(_json(['transfer-question-v1',a['sid'],a['p'],a['o'],b['sid'],b['p'],b['o']]))
    return key,a,b

def _derived_valid(a,b,key):
    if _key(a,b)==key:return True
    exp=_experiment(a,b)
    return exp is not None and exp[0]==key

def _topic(a):
    if not a or a['p'] not in {'has_part','is_a','part_of','facet:domain','facet:structure',
                                  'facet:mechanism','facet:participant'}:
        return None
    from moac_semantic import canonical
    term=canonical(a['o'])
    if 2<=len(term)<=80 and 1<=len(term.split())<=4 and all(w.isalpha() for w in term.replace('-',' ').split()):
        return term
    return None

def _get(con,uid):
    return _row(con.execute("SELECT "+FIELDS+JOIN+" AND u.unit_id=?",
                            (PUBLIC_SCOPE,uid)).fetchone())


def _exists(con,table):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                       (table,)).fetchone() is not None


def _safe_get(con,uid):
    try:return _get(con,uid)
    except (ValueError,TypeError,KeyError):return None


def step(index, cursor='', prune_cursor='', *, cap=4, excluded_topics=(), exploration_cursor='', check=lambda:None):
    """One bounded batch, atomic derived writes; keyset cursors are volatile.

    Pruning removes only invalid derived rows. Dedup is source-pair+role+value.
    Originals remain untouched. Return only aggregate data and one public topic.
    """
    if index.read_only or type(cap) is not int or not 1<=cap<=12:
        raise ValueError('INVALID_MAINTENANCE')
    check()
    stats=dict(scanned=0,added=0,duplicates=0,pruned=0,overflow=0,errors=0,
               cursor=cursor,prune_cursor=prune_cursor,topic=None,topic_unit=None,
               complete=False,stored=0,eligible=0,categories=0,experiments=0,
               exploration_cursor=exploration_cursor)
    with closing(index._connect()) as con:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=20")
        if not _exists(con,'hmem_concept_units'):
            stats.update(complete=True,cursor='',prune_cursor='',exploration_cursor='')
            return stats
        check()
        with con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(SCHEMA)
            # A bounded progress cursor also checks rows beyond the first batch.
            old=con.execute("SELECT key,left_unit,right_unit FROM "+TABLE+
                " WHERE scope=? AND key>? ORDER BY key LIMIT ?",
                (PUBLIC_SCOPE,prune_cursor,cap)).fetchall()
            for key,left,right in old:
                check()
                a,b=_safe_get(con,left),_safe_get(con,right)
                if not _derived_valid(a,b,key):
                    con.execute("DELETE FROM "+TABLE+" WHERE scope=? AND key=?",(PUBLIC_SCOPE,key))
                    stats['pruned']+=1
                stats['prune_cursor']=key
            if len(old)<cap:stats['prune_cursor']=''
            total=con.execute("SELECT count(*) FROM "+TABLE+" WHERE scope=?",(PUBLIC_SCOPE,)).fetchone()[0]
            rows=con.execute("SELECT "+FIELDS+JOIN+" AND u.unit_id>? ORDER BY u.unit_id LIMIT ?",
                             (PUBLIC_SCOPE,cursor,cap)).fetchall()
            for raw in rows:
                check()
                stats['cursor']=raw[0];stats['scanned']+=1
                try:a=_row(raw)
                except (ValueError,TypeError,KeyError):stats['errors']+=1;continue
                if not a:continue
                stats['eligible']+=1
                if a['p'] in ('is_a','facet:domain'):stats['categories']+=1
                matches=con.execute("SELECT r.unit_id FROM hmem_concept_roles r JOIN hmem_concept_units u "
                    "ON r.scope=u.scope AND r.unit_id=u.unit_id WHERE r.scope=? AND r.role IN ('object','value') "
                    "AND r.value=? AND u.kind IN ('relation','state') ORDER BY r.unit_id LIMIT 33",
                    (PUBLIC_SCOPE,a['o'])).fetchall()
                if len(matches)>32:stats['overflow']+=1
                else:
                    for (uid,) in matches:
                        check()
                        if uid==a['uid']:continue
                        b=_safe_get(con,uid);key=_key(a,b)
                        if key is None:continue
                        if con.execute("SELECT 1 FROM "+TABLE+" WHERE scope=? AND key=?",
                                       (PUBLIC_SCOPE,key)).fetchone():
                            stats['duplicates']+=1;continue
                        if total>=MAX_LINKS:stats['overflow']+=1;break
                        left,right=sorted((a['uid'],b['uid']))
                        con.execute("INSERT INTO "+TABLE+" VALUES(?,?,?,?)",
                                    (PUBLIC_SCOPE,key,left,right))
                        stats['added']+=1;total+=1
                term=_topic(a)
                if (stats['topic'] is None and term and term not in excluded_topics
                        and not con.execute("SELECT 1 FROM hmem_public_source_keys WHERE scope=? AND lookup_key=? LIMIT 1",
                                            (PUBLIC_SCOPE,term)).fetchone()):
                    stats['topic']=term;stats['topic_unit']=a['uid']
                # Rotate bounded comparisons across source units. Only a
                # compatible part/mechanism -> purpose pair can nominate a
                # transfer question; no random connection or factual edge.
                if a['p'] not in {'has_part','has_function','enables','facet:structure','facet:mechanism','facet:function'}:continue
                peers=con.execute("SELECT "+FIELDS+JOIN+" AND u.unit_id>? AND u.source_id<>? ORDER BY u.unit_id LIMIT 8",
                                  (PUBLIC_SCOPE,stats['exploration_cursor'],a['sid'])).fetchall()
                if not peers:
                    stats['exploration_cursor']=''
                    continue
                for raw_peer in peers:
                    check()
                    stats['exploration_cursor']=raw_peer[0]
                    try:b=_row(raw_peer)
                    except (ValueError,TypeError,KeyError):continue
                    exp=_experiment(a,b)
                    if not exp:continue
                    key,left,right=exp
                    if con.execute("SELECT 1 FROM "+TABLE+" WHERE scope=? AND key=?",(PUBLIC_SCOPE,key)).fetchone():continue
                    if total>=MAX_LINKS:stats['overflow']+=1;break
                    con.execute("INSERT INTO "+TABLE+" VALUES(?,?,?,?)",
                                (PUBLIC_SCOPE,key,left['uid'],right['uid']))
                    stats['experiments']+=1;stats['added']+=1;total+=1
                    break
            if len(rows)<cap:stats['cursor']='';stats['complete']=True
            stats['stored']=total
            check()
    return stats


def public_seed(value):
    """Explicit public topic only, never automatically generated from private text."""
    if not isinstance(value,str):return None
    from moac_semantic import canonical
    term=canonical(value)
    if 2<=len(term)<=80 and 1<=len(term.split())<=6 and all(w.isalpha() for w in term.replace('-',' ').split()):
        return term
    return None

def admit_seed(index,term,source,*,check):
    from moac_semantic import source_candidates,valid_public_record
    from research_sources import select_article
    check()
    if public_seed(term)!=term or not valid_public_record(source) or select_article(term,[source]) is None:
        return {'added':0}
    candidates,_=source_candidates([source],PUBLIC_SCOPE)
    check()
    # Preserve the attributable public text even if the conservative
    # extractor finds no relations. No invented classification.
    return index.ingest_public(PUBLIC_SCOPE,source,candidates,origin_scope='public-maintenance')

def admit_research(index,term,unit,source,*,check):
    """Revalidate origin and exact selection; no private-origin promotion."""
    from moac_semantic import source_candidates,valid_public_record
    from research_sources import select_article
    check()
    if not valid_public_record(source) or select_article(term,[source]) is None:
        return 0
    with closing(index._connect()) as con:
        a=_safe_get(con,unit)
        if _topic(a)!=term:return 0
        if con.execute("SELECT 1 FROM hmem_public_source_keys WHERE scope=? AND lookup_key=? LIMIT 1",
                       (PUBLIC_SCOPE,term)).fetchone():return 0
    candidates,_=source_candidates([source],PUBLIC_SCOPE)
    # Preserve an exact, valid source even when no usable relation was found.
    # Its title remains an archived source, not a learned factual concept.
    check()
    return index.ingest_public(PUBLIC_SCOPE,source,candidates,
                               origin_scope='public-maintenance')['added']


def projected_edges(index,nodes,limit=48):
    """Read-time revalidation: source-scoped nodes only, bounded projection."""
    ids={n['id'] for n in nodes}
    out=[]
    with closing(index._connect()) as con:
        if not _exists(con,TABLE):return out
        # Filter to the visible source identities before applying the display
        # cap; otherwise old invisible links can occupy the entire first page.
        source_ids=sorted({n.get('source_id') for n in nodes
                           if n.get('kind')=='sense_candidate' and isinstance(n.get('source_id'),str)})
        if not source_ids:return out
        marks=','.join('?' for _ in source_ids)
        rows=con.execute("SELECT l.key,l.left_unit,l.right_unit FROM "+TABLE+" l "
                         "JOIN hmem_concept_units a ON a.scope=l.scope AND a.unit_id=l.left_unit "
                         "JOIN hmem_concept_units b ON b.scope=l.scope AND b.unit_id=l.right_unit "
                         "WHERE l.scope=? AND a.source_id IN ("+marks+") AND b.source_id IN ("+marks+") "
                         "ORDER BY l.key LIMIT ?", (PUBLIC_SCOPE,*source_ids,*source_ids,limit)).fetchall()
        for key,left,right in rows:
            a,b=_safe_get(con,left),_safe_get(con,right)
            if not _derived_valid(a,b,key):continue
            node=lambda x:'concept:'+_sha(_json([PUBLIC_SCOPE,'sense_candidate',x['s'],x['sid']]))
            x,y=node(a),node(b)
            if x not in ids or y not in ids:continue
            exp=_experiment(a,b)
            if exp is not None and exp[0]==key:
                _,part,purpose=exp
                from memory_hypothesis_review import projection
                review=projection(con,key,part,purpose)
                out.append(dict(source=node(part),target=node(purpose),
                    label='Investigar transferência: '+part['o']+' → '+purpose['o'],
                    status='COMPOSITION_QUESTION',origin='PUBLIC_MAINTENANCE_EXPERIMENT',
                    composition_id='derived:'+key,composition_label=(part['o']+' → '+purpose['o'])[:256],
                    investigation=review,
                    layer='derived',reference=part['url'],target_reference=purpose['url'],
                    evidence=part['evidence'],target_evidence=purpose['evidence'],
                    evidence_id=part['uid'],target_evidence_id=purpose['uid'],
                    test='Verificar se o componente poderia atender à função nas condições do alvo; buscar contraexemplos.',
                    facts_verified=False,identity_verified=False,action_authorized=False))
                continue
            out.append(dict(source=x,target=y,label=a['p']+' · '+a['o'],
                status='ANALOGY_CANDIDATE',origin='PUBLIC_MAINTENANCE',
                layer='derived',reference=a['url'],target_reference=b['url'],
                evidence=a['evidence'],target_evidence=b['evidence'],
                evidence_id=a['uid'],target_evidence_id=b['uid'],facts_verified=False))
    return out
