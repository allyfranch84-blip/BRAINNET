"""Conservative admission of local teacher proposals on explicit public queue.
Reuse the public-study format, not an independent knowledge bank.
Literal alignment does not establish truth or entailment.
"""
import re
from moac_public_study import parse_study
from moac_semantic import canonical,PUBLIC_QUALIFIED,public_value_kind,valid_public_record

MODES=('economic','adaptive','deep')
MAX_CALLS=32

def should_study(mode,candidates):
    return mode=='deep' or (mode=='adaptive' and len(candidates)<2)

def grounded_claims(source,raw):
    if not valid_public_record(source) or not isinstance(raw,str) or len(raw)>16000:
        raise ValueError('INVALID_TEACHER_OUTPUT')
    rows=parse_study(source,raw)
    body=source['extract'];out=[];seen=set()
    for row in rows:
        # Require a complete literal sentence (not a fragment hiding a
        # preceding negation or following condition). No fuzzy evidence.
        span=row['evidence']
        pos=body.find(span)
        if pos<0 or body.count(span)!=1 or not span.endswith('.'):continue
        if pos and body[:pos].rstrip()[-1:] not in ('.','!','?'):continue
        if PUBLIC_QUALIFIED.search(span):continue
        val=canonical(row['value'])
        if not val or not re.search(r'(?<!\w)'+re.escape(val)+r'(?!\w)',canonical(span)):continue
        facet=row['facet']
        if facet!='definition' and public_value_kind('facet:'+facet,val)=='description':continue
        # The paraphrase remains unverified, and must not erase explicit
        # role conditions. Do not admit modal/negative text to this path.
        if PUBLIC_QUALIFIED.search(row['claim']):continue
        key=(facet,val)
        if key in seen:continue
        seen.add(key);out.append(row)
    return out
