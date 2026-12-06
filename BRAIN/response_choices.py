"""Transient, single-use response choices. No page text can grant authority."""
import re
import time
import uuid

def choice_answer(text, pending):
    if not isinstance(text,str):return None
    raw=text.strip().casefold()
    m=re.fullmatch(r'/decisao ([a-f0-9]{32}) (sim|nao)',raw)
    if m:return (m[1],m[2])
    if not pending:return None
    raw=' '.join(raw.rstrip('.!').split())
    if raw in ('sim','pode clicar','pode clicar nele','pode clicar nela','sim, pode clicar','sim pode clicar'):
        return pending['id'],'sim'
    if raw in ('não','nao','não clique','nao clique','cancelar','cancele'):
        return pending['id'],'nao'
    return None

def make_link_choice(context,chat,observed,results_only,clock=time.monotonic):
    if not isinstance(chat,str) or not chat or observed.get('link_rejection')!='sponsored':return None
    identity=observed.get('reference_identity')
    target=observed.get('_confirmation_target')
    if not identity or not target or target.get('sponsored') is not True:return None
    return {'id':uuid.uuid4().hex,'kind':'sponsored_link','context':dict(context),'chat':chat,
            'identity':identity,'ordinal':observed['visible_ordinal'],'results_only':results_only,
            'target':target,'expires':clock()+120}

def public_choice(pending):
    return {'id':pending['id'],'kind':pending['kind'],'options':[{'id':'sim','label':'Sim'},{'id':'nao','label':'Não'}],'expires_in_seconds':120}

def choice_valid(pending,ident,context,chat,clock=time.monotonic):
    return bool(pending and pending['id']==ident and pending['chat']==chat
                and pending['context']==context and clock()<pending['expires'])
