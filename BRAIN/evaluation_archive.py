"""Persistent, local-only transcript of synthetic evaluations, not user memory.

Controller and Kernel share only this dedicated database. No replay, no tools,
no fact admission. Historical import is idempotent and restricted to attributed
evaluation receipts from the configured private mailbox.
"""
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from contextlib import closing

def path_for_controller():
    base=os.environ.get('LOCALAPPDATA')
    return Path(base)/'BRAINNET'/'Supervisao'/'evaluation.sqlite3' if base else None

def valid_id(x):return type(x) is str and re.fullmatch('[a-f0-9]{32}',x) is not None

class EvaluationArchive:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self._db()) as con,con:
            con.execute("""CREATE TABLE IF NOT EXISTS evaluation_turns(
                trial_id TEXT PRIMARY KEY, dialogue_id TEXT NOT NULL, batch_id TEXT,
                mode TEXT NOT NULL, question TEXT NOT NULL, shared_context INTEGER NOT NULL,
                created REAL NOT NULL, position INTEGER NOT NULL,
                receipt TEXT NOT NULL, updated REAL NOT NULL, origin TEXT NOT NULL)""")
    def _db(self):return sqlite3.connect(self.path,timeout=5)
    def add(self,items,dialogue,batch,shared,origin='local',created=None):
        stamp=time.time() if created is None else created
        if not valid_id(dialogue) or (batch is not None and not valid_id(batch)):raise ValueError('Invalid evaluation identity')
        with closing(self._db()) as con,con:
            for index,item in enumerate(items):
                tid=item['trial_id'];mode=item['mode'];question=item['text']
                if not valid_id(tid) or mode not in ('chat','interpret','moac') or not isinstance(question,str) or not 1<=len(question)<=280:raise ValueError('Invalid evaluation item')
                row=con.execute('SELECT dialogue_id,batch_id,mode,question FROM evaluation_turns WHERE trial_id=?',(tid,)).fetchone()
                if row is not None:
                    if row!=(dialogue,batch,mode,question):raise ValueError('Evaluation identity conflict')
                    continue
                receipt=json.dumps({'trial_id':tid,'mode':mode,'status':'QUEUED'},ensure_ascii=False)
                con.execute('INSERT INTO evaluation_turns VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                            (tid,dialogue,batch,mode,question,int(shared),stamp,index,receipt,stamp,origin))
    def update(self,receipt):
        if not isinstance(receipt,dict) or not valid_id(receipt.get('trial_id')) or receipt.get('status') not in ('QUEUED','RUNNING','COMPLETED','FAILED','INTERRUPTED'):return False
        raw=json.dumps(receipt,ensure_ascii=False)
        if len(raw.encode())>16384:return False
        with closing(self._db()) as con,con:
            row=con.execute('SELECT receipt,mode FROM evaluation_turns WHERE trial_id=?',(receipt['trial_id'],)).fetchone()
            if not row:return False
            previous=json.loads(row[0])
            if previous.get('status') in ('COMPLETED','FAILED'):return previous==receipt
            if receipt.get('mode',row[1])!=row[1]:return False
            con.execute('UPDATE evaluation_turns SET receipt=?,updated=? WHERE trial_id=?',(raw,time.time(),receipt['trial_id']))
        return True
    def interrupt_pending(self):
        with closing(self._db()) as con,con:
            for tid,raw in con.execute('SELECT trial_id,receipt FROM evaluation_turns').fetchall():
                old=json.loads(raw)
                if old.get('status') in ('QUEUED','RUNNING'):
                    old['status']='INTERRUPTED'
                    con.execute('UPDATE evaluation_turns SET receipt=?,updated=? WHERE trial_id=?',(json.dumps(old),time.time(),tid))
    def listing(self):
        with closing(self._db()) as con:
            rows=con.execute('''SELECT dialogue_id,batch_id,count(*),max(created),min(question)
                 FROM evaluation_turns GROUP BY dialogue_id,batch_id ORDER BY max(created) DESC LIMIT 200''').fetchall()
        return [{'dialogue_id':d,'batch_id':b,'total':n,'created':stamp,'preview':q} for d,b,n,stamp,q in rows]
    def load(self,dialogue,batch):
        if not valid_id(dialogue) or (batch is not None and not valid_id(batch)):raise ValueError('Invalid identity')
        with closing(self._db()) as con:
            rows=con.execute('''SELECT trial_id,mode,question,shared_context,receipt,origin,created
                FROM evaluation_turns WHERE dialogue_id=? AND batch_id IS ? ORDER BY created,position,trial_id LIMIT 48''',(dialogue,batch)).fetchall()
        return [{'trial_id':t,'mode':m,'question':q,'shared_context':bool(s),'receipt':json.loads(r),'origin':o,'created':c} for t,m,q,s,r,o,c in rows]
    def existing(self,tid):
        with closing(self._db()) as con:
            return con.execute('SELECT 1 FROM evaluation_turns WHERE trial_id=?',(tid,)).fetchone() is not None

def recover_mailbox(archive,comments,account_id,validate,author_id,session):
    # Never ingest regular chat, arbitrary comments, or unauthenticated receipts.
    from datetime import datetime
    requests={};receipts=[]
    for row in comments:
        try:
            if row.get('user',{}).get('id')==author_id:
                stamp=datetime.fromisoformat(row['created_at'].replace('Z','+00:00')).timestamp()
                req=validate(row,author_id=author_id,session=session,now=stamp,lifecycle=True)
                if req and req['tool'] in ('eval_submit','eval_batch_submit','eval_result','eval_batch_result'):
                    requests[row['id']]=(req,stamp)
            if row.get('user',{}).get('id')==account_id and row.get('created_at')==row.get('updated_at'):
                body=row.get('body') or ''
                match=re.match(r'^<!-- brainnet-receipt:(\d+) -->\n\n',body)
                if match and len(body)<=65000:
                    p=json.loads(body[match.end():])
                    if p.get('request_id')==int(match[1]):
                        receipts.append((int(match[1]),p))
        except (ValueError,TypeError,KeyError,AttributeError):continue
    # First bind only acknowledged submissions to exact IDs and questions.
    accepted={}
    for rid,p in receipts:
        pair=requests.get(rid)
        if not pair:continue
        req,stamp=pair
        if p.get('tool')!=req['tool'] or req['tool'] not in ('eval_submit','eval_batch_submit'):continue
        try:
            result=json.loads(p['receipt']['content'][0]['text'])
            if req['tool']=='eval_submit':
                if result.get('trial_id')!=req['trial_id'] or result.get('status') not in ('QUEUED','RUNNING','COMPLETED'):continue
                items=[{k:req[k] for k in ('trial_id','mode','text')}];bid=None;shared=True
            else:
                items=req['items'];bid=req['batch_id'];shared=req['shared_context']
                if result.get('status')!='QUEUED' or result.get('batch_id')!=bid or result.get('trial_ids')!=[i['trial_id'] for i in items]:continue
            archive.add(items,req['dialogue_id'],bid,shared,origin='private_mailbox',created=stamp)
            for item in items:accepted[item['trial_id']]=(bid,item['mode'])
        except (ValueError,TypeError,KeyError,AttributeError):continue
    for rid,p in receipts:
        pair=requests.get(rid)
        if not pair:continue
        req,_=pair
        if p.get('tool')!=req['tool'] or req['tool'] not in ('eval_result','eval_batch_result'):continue
        try:
            result=json.loads(p['receipt']['content'][0]['text'])
            if req['tool']=='eval_result':
                if result.get('trial_id')!=req['trial_id']:continue
                rows=[result]
            else:
                if result.get('batch_id')!=req['batch_id']:continue
                rows=result.get('results',[])
            for receipt in rows:
                info=accepted.get(receipt.get('trial_id'))
                if info and receipt.get('mode')==info[1] and receipt.get('status') in ('COMPLETED','FAILED') and (req['tool']=='eval_result' or info[0]==req['batch_id']):
                    archive.update(receipt)
        except (ValueError,TypeError,KeyError,AttributeError):continue
