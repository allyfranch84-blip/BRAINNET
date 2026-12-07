"""Bounded study windows of one immutable public document.
Window offsets reference the original stored text; never store windows as
new source identities or independent corroboration. Unprocessed text remains.
"""
from moac_semantic import valid_public_record,canonical,SOURCE_ORIGIN
from moac_public_study import proposals
from moac_conceptual_memory import PUBLIC_SCOPE,MAX_SOURCE
from public_link_research import MAX_DOCUMENT,MAX_TEXT

MAX_WINDOWS=8

def valid_document(source):
    return (isinstance(source,dict) and isinstance(source.get('extract'),str)
            and 1<=len(source['extract'])<=min(MAX_DOCUMENT,MAX_SOURCE)
            and valid_public_record({**source,'extract':source['extract'][:MAX_TEXT]}))

def windows(source):
    """Complete punctuation-bounded spans, no synthetic punctuation.
    Up to 12 sentences per window (extractor scans at most 16).
    Oversized sentences and trailing partial text remain archived, not studied.
    This is conservative boundary detection, not a Portuguese NLP tokenizer.
    """
    if not valid_document(source):raise ValueError('INVALID_PUBLIC_DOCUMENT')
    text=source['extract'];spans=[];start=0;depth=0
    for i,ch in enumerate(text):
        if ch=='(':depth+=1
        elif ch==')':depth=max(0,depth-1)
        elif ch in '.!?' and depth==0 and (i+1==len(text) or text[i+1].isspace()):
            spans.append((start,i+1));start=i+1
    result=[];group=[]
    def flush():
        if group and len(result)<MAX_WINDOWS:
            a,z=group[0][0],group[-1][1]
            result.append((a,z,{**source,'extract':text[a:z]}))
        group.clear()
    for a,z in spans:
        while a<z and text[a].isspace():a+=1
        if z-a>MAX_TEXT:
            flush();continue
        if group and (z-group[0][0]>MAX_TEXT or len(group)>=12):flush()
        group.append((a,z))
    flush()
    return result

def ingest_document(index,source,units=()):
    if not valid_document(source):raise ValueError('INVALID_PUBLIC_DOCUMENT')
    keys=[canonical(source['title'])]
    alias=source.get('resolved_from')
    if source.get('identity_resolution')=='MEDIAWIKI_REDIRECT' and isinstance(alias,str) and 1<=len(alias)<=160:
        keys.append(canonical(alias))
    return index.ingest(PUBLIC_SCOPE,kind='public',reference=source['url'],label=source['title'],
        text=source['extract'],proposals=list(units),origin_scope='public-maintenance',lookup_keys=keys)

def checked_window(source,segment,offset):
    if not valid_document(source) or not valid_public_record(segment) or type(offset) is not int or offset<0:
        raise ValueError('INVALID_WINDOW')
    body=segment['extract']
    if segment['url']!=source['url'] or segment['title']!=source['title'] or source['extract'][offset:offset+len(body)]!=body:
        raise ValueError('WINDOW_EVIDENCE_MISMATCH')
    return body

def relation_units(source,segment,offset,candidates):
    body=checked_window(source,segment,offset);out=[]
    for c in candidates[:8]:
        if c.source!=SOURCE_ORIGIN or c.source_url!=source['url'] or c.source_title!=source['title'] or c.relation.negative:continue
        span=c.source_span
        if not span or body.count(span)!=1:continue
        start=offset+body.index(span);r=c.relation
        roles=dict(subject=r.subject,predicate=r.predicate,object=r.object,subject_surface=c.subject_surface,object_surface=c.object_surface)
        if c.source_alias:roles['alias']=c.source_alias
        out.append(dict(kind='relation',roles=roles,gloss='',start=start,end=start+len(span)))
    return out

def study_units(source,segment,offset,claims):
    checked_window(source,segment,offset)
    return [{**u,'start':u['start']+offset,'end':u['end']+offset} for u in proposals(segment,claims)]
