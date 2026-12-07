"""Bounded public investigation of durable composition questions.

Co-mention is a retrieval signal, never semantic verification. Results link
to a third attributable source in the same H-MEM. No new facts, teacher,
private query, independent scheduler or destructive memory operation.
"""
import re
from contextlib import closing
from moac_conceptual_memory import PUBLIC_SCOPE, _source_text, _sha, _json
from moac_semantic import canonical, valid_public_record, source_candidates, PUBLIC_URL
from memory_maintenance import TABLE, _exists, _safe_get, _experiment, public_seed

REVIEW_TABLE='hmem_public_derived_review'
SCHEMA="""CREATE TABLE IF NOT EXISTS hmem_public_derived_review (
 scope TEXT NOT NULL, key TEXT NOT NULL, status TEXT NOT NULL,
 source_id TEXT, start INTEGER, end INTEGER,
 PRIMARY KEY(scope,key),
 FOREIGN KEY(scope,key) REFERENCES hmem_public_derived_links(scope,key) ON DELETE CASCADE,
 FOREIGN KEY(scope,source_id) REFERENCES hmem_concept_sources(scope,source_id) ON DELETE CASCADE
)"""


def _terms(a,b):
    # Only exact public component and purpose literals; bounded query.
    x,y=public_seed(a['o']),public_seed(b['o'])
    if not x or not y or x==y or len(x)+len(y)>150:return None
    return x,y


def _load(con,key):
    row=con.execute("SELECT left_unit,right_unit FROM "+TABLE+" WHERE scope=? AND key=?",
                    (PUBLIC_SCOPE,key)).fetchone()
    if not row:return None
    exp=_experiment(_safe_get(con,row[0]),_safe_get(con,row[1]))
    if not exp or exp[0]!=key:return None
    terms=_terms(exp[1],exp[2])
    if not terms:return None
    return exp[1],exp[2],terms


def nominate(index,cursor='',*,check=lambda:None):
    """Bounded keyset sweep; no schema write on read."""
    with closing(index._connect()) as con:
        if not _exists(con,TABLE):return None,''
        where=" WHERE d.scope=? AND d.key>?"
        if _exists(con,REVIEW_TABLE):
            where+=" AND NOT EXISTS (SELECT 1 FROM "+REVIEW_TABLE+" v WHERE v.scope=d.scope AND v.key=d.key)"
        rows=con.execute("SELECT d.key FROM "+TABLE+" d"+where+" ORDER BY d.key LIMIT 12",
                         (PUBLIC_SCOPE,cursor)).fetchall()
        for (key,) in rows:
            check()
            item=_load(con,key)
            if item:
                a,b,terms=item
                return dict(key=key,query=' '.join(terms),terms=terms),key
        return None,rows[-1][0] if len(rows)==12 else ''


def _mention(body,terms):
    """Same bounded literal sentence, with exact token boundaries."""
    for m in re.finditer(r"[^.!?\n]+[.!?]?",body):
        if not 12<=len(m.group())<=600:continue
        normalized=' '.join(m.group().casefold().split())
        if all(re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)',normalized)
               for t in terms):
            return m.start(),m.end()
    return None


def _third_source(source,a,b):
    return (valid_public_record(source)
            and source['url'] not in (a['url'],b['url'])
            and canonical(source['title']) not in (canonical(a['label']),canonical(b['label'])))


def investigate(index,job,rows,*,check=lambda:None):
    """Store a bounded examination receipt after revalidating its premises.

    The caller controls network and authorization; this accepts only
    retrieved public records. A no-match result says nothing about truth.
    """
    check()
    key=job['key']
    with closing(index._connect()) as con:
        item=_load(con,key)
        if not item or tuple(job['terms'])!=item[2]:return {'status':'STALE_HYPOTHESIS','added':0}
        a,b,terms=item
        if _exists(con,REVIEW_TABLE) and con.execute("SELECT 1 FROM "+REVIEW_TABLE+
               " WHERE scope=? AND key=?",(PUBLIC_SCOPE,key)).fetchone():
            return {'status':'ALREADY_REVIEWED','added':0}
    found=None
    if not isinstance(rows,list):raise ValueError('INVALID_PUBLIC_RESULTS')
    for source in rows[:3]:
        check()
        if _third_source(source,a,b):
            span=_mention(source['extract'],terms)
            if span:
                found=({k:source[k] for k in ('title','extract','url')},span)
                break
    status='NO_MATCH_IN_RETURNED_EXCERPTS';sid=start=end=None;added=0
    if found:
        source,(start,end)=found
        candidates,_=source_candidates([source],PUBLIC_SCOPE)
        check()
        result=index.ingest_public(PUBLIC_SCOPE,source,candidates,origin_scope='public-maintenance')
        sid=result['source_id'];added=result['added']
        status='CO_MENTION_UNVERIFIED'
    check()
    with closing(index._connect()) as con,con:
        con.execute("BEGIN IMMEDIATE")
        item=_load(con,key)
        if not item or item[2]!=terms:return {'status':'STALE_HYPOTHESIS','added':added}
        con.execute(SCHEMA)
        check()
        con.execute("INSERT OR IGNORE INTO "+REVIEW_TABLE+" VALUES(?,?,?,?,?,?)",
                    (PUBLIC_SCOPE,key,status,sid,start,end))
    return {'status':status,'added':added}


def projection(con,key,a,b):
    if not _exists(con,REVIEW_TABLE):return None
    row=con.execute("SELECT status,source_id,start,end FROM "+REVIEW_TABLE+
                    " WHERE scope=? AND key=?",(PUBLIC_SCOPE,key)).fetchone()
    if not row:return None
    status,sid,start,end=row
    base=dict(status=status,facts_verified=False)
    if status=='NO_MATCH_IN_RETURNED_EXCERPTS':return base
    if status!='CO_MENTION_UNVERIFIED':return None
    record=con.execute("SELECT label,reference,compressed,digest,chars,raw_bytes FROM hmem_concept_sources "
                       "WHERE scope=? AND source_id=? AND kind='public'",(PUBLIC_SCOPE,sid)).fetchone()
    if not record:return None
    label,url,blob,digest,chars,nbytes=record
    if sid!=_sha(_json(['public',url,digest])) or not PUBLIC_URL.fullmatch(url):return None
    try:body=_source_text(blob,digest,chars,nbytes)
    except (ValueError,TypeError):return None
    if not (type(start) is int and type(end) is int and 0<=start<end<=len(body)):return None
    terms=_terms(a,b)
    if not terms or not _third_source(dict(title=label,url=url,extract=body),a,b):return None
    evidence=body[start:end]
    if _mention(evidence,terms)!=(0,len(evidence)):return None
    return dict(base,title=label,reference=url,evidence=evidence)
