"""Durable public research queue in the existing HMEM SQLite database.

No background start or network access on restore. The checkpoint contains
public user-entered jobs, cursors and source references, not a second copy of
the archived document. Unit commits are idempotent; a crash between an HMEM
unit commit and checkpoint can replay that window, never skip it.
"""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

TABLE='hmem_public_research_checkpoint'
MAX_BYTES=128*1024
STATUS={'PENDING','INCORPORATED','ARCHIVED_NO_NEW_RELATION','NO_SOURCE','NETWORK_ERROR','UNSUPPORTED_SOURCE','ATTEMPTS_EXHAUSTED'}

def save(path,queue,next_id):
    payload=json.dumps({'version':1,'next_id':next_id,'queue':queue},ensure_ascii=False,separators=(',',':'),allow_nan=False)
    if len(payload.encode('utf-8'))>MAX_BYTES:raise ValueError('QUEUE_CHECKPOINT_LIMIT')
    with closing(sqlite3.connect(path,timeout=.5)) as con:
        with con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('CREATE TABLE IF NOT EXISTS '+TABLE+' (id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL)')
            con.execute('INSERT INTO '+TABLE+' VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(payload,))

def load(path):
    from public_link_research import queue_item
    from public_document_study import windows,valid_document
    from moac_conceptual_memory import PUBLIC_SCOPE,_source_text,_sha,_json
    path=Path(path).resolve()
    if not path.is_file():return [],0,{}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.5)) as con:
        if not con.execute('SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=?',(TABLE,)).fetchone():return [],0,{}
        raw=con.execute('SELECT payload FROM '+TABLE+' WHERE id=1 AND length(CAST(payload AS BLOB))<=?',(MAX_BYTES,)).fetchone()
        if raw is None:raise ValueError('QUEUE_CHECKPOINT_MISSING')
        data=json.loads(raw[0])
        if not isinstance(data,dict) or data.get('version')!=1:raise ValueError('QUEUE_CHECKPOINT_VERSION')
        queue=data.get('queue');next_id=data.get('next_id')
        if not isinstance(queue,list) or len(queue)>64 or type(next_id) is not int or not 0<=next_id<=2**53-1:
            raise ValueError('QUEUE_CHECKPOINT_SHAPE')
        ids=set();pending=0;documents={}
        for row in queue:
            if not isinstance(row,dict):raise ValueError('QUEUE_ROW')
            rid=row.get('id');state=row.get('status')
            if type(rid) is not int or not 1<=rid<=next_id or rid in ids or state not in STATUS:
                raise ValueError('QUEUE_ROW')
            ids.add(rid)
            if queue_item(row.get('value'))!=(row.get('kind'),row.get('value')):raise ValueError('QUEUE_INPUT')
            if type(row.get('attempts')) is not int or not 0<=row['attempts']<=3:raise ValueError('QUEUE_ATTEMPTS')
            for k in ('added','candidates','sentences','filtered','teacher_added','teacher_candidates','segments_total','segments_done','study_chars','text_chars'):
                if k in row and (type(row[k]) is not int or not 0<=row[k]<=1000000):raise ValueError('QUEUE_COUNTER')
            if row.get('teacher_status') in ('TEACHER_RUNNING','TEACHER_PROPOSALS'):
                row['teacher_status']='TEACHER_INTERRUPTED'
            if state!='PENDING':continue
            pending+=1
            sid=row.get('source_id')
            if sid is None:
                if 'segments_done' in row:raise ValueError('QUEUE_SOURCE_MISSING')
                continue
            if not isinstance(sid,str) or not re.fullmatch(r'[0-9a-f]{64}',sid):raise ValueError('QUEUE_SOURCE_ID')
            record=con.execute('SELECT reference,label,compressed,digest,chars,raw_bytes FROM hmem_concept_sources WHERE scope=? AND kind=\'public\' AND source_id=?',(PUBLIC_SCOPE,sid)).fetchone()
            if not record:raise ValueError('QUEUE_SOURCE_MISSING')
            url,title,*stored=record
            body=_source_text(*stored)
            if _sha(_json(['public',url,_sha(body)]))!=sid:raise ValueError('QUEUE_SOURCE_ID')
            source=dict(title=title,url=url,extract=body,truncated=bool(row.get('truncated')),reader=row.get('reader','HTML_OR_TOPIC'))
            alias=row.get('resolved_from')
            if alias is not None:
                if not isinstance(alias,str) or not 1<=len(alias)<=160:raise ValueError('QUEUE_ALIAS')
                source.update(identity_resolution='MEDIAWIKI_REDIRECT',resolved_from=alias)
            if not valid_document(source):raise ValueError('QUEUE_SOURCE_INVALID')
            plan=windows(source)
            if (row.get('segment_ranges')!=[[a,z] for a,z,_ in plan] or row.get('segments_total')!=len(plan)
                    or type(row.get('segments_done')) is not int or not 0<=row['segments_done']<=len(plan)):
                raise ValueError('QUEUE_CURSOR_INVALID')
            documents[rid]=(source,plan)
        if pending>32:raise ValueError('QUEUE_PENDING_LIMIT')
        return queue,next_id,documents
