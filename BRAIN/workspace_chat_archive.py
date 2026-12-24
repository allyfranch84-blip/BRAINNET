
"""Conversation archive, separate from motor authorization and user notes."""
import sqlite3
import json
import os
import re
from pathlib import Path
from time import time
from contextlib import closing
import uuid

# Fixed identities survive browser storage resets. Older untagged conversations
# stay with their original owner and are never guessed from message text.
SPECIALISTS = {name:uuid.uuid5(uuid.NAMESPACE_URL,'brainnet:chat:v1:'+name).hex
               for name in ('notes','editor','vision')}

def _db():
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "BRAINNET"
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "workspace_chats.sqlite3", timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT NOT NULL, messages TEXT NOT NULL, updated REAL NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS chat_folders (id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE)")
    con.execute("CREATE TABLE IF NOT EXISTS chat_metadata (id TEXT PRIMARY KEY, folder_id TEXT, parent_id TEXT, fork_index INTEGER, deleted INTEGER NOT NULL DEFAULT 0)")
    return con

def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value):
        raise ValueError("ID de conversa inválido")
    return value

# Backend-owned metadata in the existing message archive, not another store.
# Do not accept workingAnchor metadata from the GUI.
def _anchor_metadata(text, receipt):
    import hashlib
    if not isinstance(text,str) or len(text)>32000 or not isinstance(receipt,dict):
        return None
    digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
    if receipt.get('source_sha256')!=digest or not isinstance(receipt.get('anchors'),list):
        return None
    anchors=[]
    for a in receipt['anchors'][:48]:
        if not isinstance(a,dict):continue
        start,end=a.get('start'),a.get('end')
        kind=a.get('kind')
        if (type(start) is int and type(end) is int and 0<=start<end<=len(text)
                and end-start<=160 and kind in ('objective','constraint','evidence','hypothesis','example','question','reference')):
            anchors.append({'start':start,'end':end,'kind':kind})
    return {'source_sha256':digest,'anchors':anchors} if anchors else None


def _merge_working_anchors(rows, prior_rows, pending):
    """Bind only unique exact user sources; edits and removals invalidate metadata."""
    import hashlib
    def key(row):
        value=row.get('id')
        return value if isinstance(value,str) and 0<len(value)<=128 else None
    old={}
    for row in prior_rows:
        if row.get('role')=='user' and key(row):
            old.setdefault(key(row),[]).append(row)
    # Reject incoming annotations even if this helper is called directly.
    for row in rows:row.pop('workingAnchor',None)
    users=[r for r in rows if r.get('role')=='user' and key(r)]
    ids={}; digests={}
    wanted={r.get('source_sha256') for r in pending[:12] if isinstance(r,dict)}
    for row in users:
        ids.setdefault(key(row),[]).append(row)
        if wanted and len(row['text'])<=32000:
            digest=hashlib.sha256(row['text'].encode('utf-8')).hexdigest()
            if digest in wanted:digests.setdefault(digest,[]).append(row)
    for row in users:
        previous=old.get(key(row),[])
        if len(ids[key(row)])==len(previous)==1:
            meta=_anchor_metadata(row['text'],previous[0].get('workingAnchor'))
            if meta:row['workingAnchor']=meta
    bound=[]
    for receipt in pending[:12]:
        if not isinstance(receipt,dict):continue
        matches=digests.get(receipt.get('source_sha256'),[])
        if len(matches)!=1:continue
        row=matches[0]
        if len(ids[key(row)])!=1:continue
        meta=_anchor_metadata(row['text'],receipt)
        if meta:
            row['workingAnchor']=meta
            bound.append(receipt['source_id'])
    # Keep at most 32 annotated sources; full conversation is unaffected.
    for row in [r for r in users if 'workingAnchor' in r][:-32]:
        row.pop('workingAnchor',None)
    return bound


def working_sources(chat_id):
    """Return only scoped, integrity-checked, annotated user messages."""
    rows=load(chat_id)
    return [(r,meta) for r in rows if r.get('role')=='user'
            and isinstance(r.get('id'),str)
            and (meta:=_anchor_metadata(r.get('text'),r.get('workingAnchor')))]


def save(chat_id, messages, *, working_pending=(), expected_rows=None):
    _id(chat_id)
    if not isinstance(messages, list) or len(messages) > 10000:
        raise ValueError("Histórico excede o limite de 10.000 mensagens")
    rows = []
    for m in messages:
        if not isinstance(m, dict) or m.get("role") not in ("user", "ai") or not isinstance(m.get("text"), str):
            raise ValueError("Mensagem inválida")
        if len(m["text"]) > 500000:
            raise ValueError("Mensagem excede o limite do arquivo")
        row={k:m[k] for k in ("id","role","text","durationMs","timestamp","taskId","resultStatus") if k in m}
        workspace=m.get("workspace")
        if isinstance(workspace,dict) and workspace.get("surface")=="editor":
            path=workspace.get("path");sha=workspace.get("sha")
            first=workspace.get("first");last=workspace.get("last")
            mode=workspace.get("mode")
            if (isinstance(path,str) and 0<len(path)<=512 and isinstance(sha,str)
                    and re.fullmatch(r"[a-f0-9]{64}",sha) and type(first) is int and type(last) is int
                    and 1<=first<=last and mode in ("audit","propose")):
                row["workspace"]={"surface":"editor","path":path,"sha":sha,"first":first,"last":last,"mode":mode}
        if m["role"]=="ai" and "cognitiveTrace" in m:
            from cognitive_trace import archive_projection
            trace=archive_projection(m.get("cognitiveTrace"),m.get("taskId"))
            if trace:row["cognitiveTrace"]=trace
        ref=m.get("noteRef")
        if (m["role"]=="ai" and isinstance(ref,dict) and isinstance(ref.get("id"),str)
                and re.fullmatch(r"[a-f0-9]{32}",ref["id"]) and isinstance(ref.get("title"),str)
                and 0<len(ref["title"])<=160 and type(ref.get("revision")) is int and ref["revision"]>0
                and isinstance(ref.get("preview"),str) and len(ref["preview"])<=480):
            row["noteRef"]={k:ref[k] for k in ("id","title","revision","preview")}
        if "visual" in m and (m["role"]=="ai" or (isinstance(m["visual"],dict) and
                m["visual"].get("type") in ("diagram","bar_chart","line_chart","scene"))):
            from visual_representation import validate_visual
            try:
                row["visual"]=validate_visual(m["visual"])
            except (ValueError,TypeError,OverflowError):
                pass  # Keep textual fallback; never archive invalid visual data.
        rows.append(row)
    raw = json.dumps(rows, ensure_ascii=False)
    if len(raw.encode("utf-8")) > 16*1024*1024:
        raise ValueError("Conversa excede 16 MiB; crie outra")
    title = next((m["text"].strip().replace("\n"," ")[:70] for m in rows if m["role"]=="user" and m["text"].strip()), "Nova conversa")
    with closing(_db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        meta = con.execute("SELECT deleted,parent_id FROM chat_metadata WHERE id=?", (chat_id,)).fetchone()
        if meta and meta[0]:
            raise ValueError("Conversa removida; salvamento recusado.")
        prior = con.execute("SELECT title,messages FROM chats WHERE id=?", (chat_id,)).fetchone()
        prior_rows=json.loads(prior[1]) if prior else []
        if expected_rows is not None and prior_rows!=expected_rows:
            raise ValueError("O histórico mudou durante a geração. Resposta não gravada.")
        bound=_merge_working_anchors(rows,prior_rows,working_pending)
        raw=json.dumps(rows,ensure_ascii=False)
        if len(raw.encode('utf-8'))>16*1024*1024:
            # Never reject otherwise valid user history merely to retain a hint.
            for row in rows:row.pop('workingAnchor',None)
            raw=json.dumps(rows,ensure_ascii=False)
            bound=[]
        if prior and prior_rows == rows:
            return {"ok":True,"title":prior[0],"changed":False,**({"working_bound":bound} if bound else {})}
        # Only an empty draft or the shell's single synthetic welcome is
        # suppressed. Assistant-only substantive records are valid archive data.
        welcome_only = (len(rows)==1 and rows[0]["role"]=="ai"
                        and rows[0]["text"]=="BRAINNET pronta.")
        if not prior and (not rows or welcome_only):
            return {"ok":True,"title":title,"changed":False}
        if prior and meta and meta[1]:
            title = prior[0]
        con.execute("INSERT INTO chats VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,messages=excluded.messages,updated=excluded.updated", (chat_id,title,raw,time()))
    return {"ok":True,"title":title,"changed":True,**({"working_bound":bound} if bound else {})}

def listing():
    with closing(_db()) as con, con:
        rows=con.execute("SELECT c.id,c.title,c.updated,m.folder_id,m.parent_id,m.fork_index FROM chats c LEFT JOIN chat_metadata m ON c.id=m.id WHERE COALESCE(m.deleted,0)=0 ORDER BY c.updated DESC,c.id").fetchall()
    return [{"id":r[0],"title":r[1],"updated":r[2],"folder_id":r[3],"parent_id":r[4],"fork_index":r[5]} for r in rows if r[0] not in SPECIALISTS.values()]

def load(chat_id):
    with closing(_db()) as con, con:
        chat_id=_id(chat_id)
        if con.execute("SELECT 1 FROM chat_metadata WHERE id=? AND deleted=1",(chat_id,)).fetchone():
            raise ValueError("Conversa removida.")
        row=con.execute("SELECT messages FROM chats WHERE id=?", (chat_id,)).fetchone()
    return json.loads(row[0]) if row else []

def editor_history(chat_id, path, sha):
    """Bounded data from the same chat and exact source revision, not authority."""
    if not isinstance(chat_id,str):
        return []
    rows=load(chat_id)
    selected=[]
    remaining=1600
    for row in reversed(rows):
        ctx=row.get("workspace") or {}
        if ctx.get("surface")!="editor" or ctx.get("path")!=path or ctx.get("sha")!=sha:
            continue
        # The caller saves its current human message before inference. It is
        # supplied separately as instruction, so skip it here.
        if not selected and row is rows[-1] and row["role"]=="user":
            continue
        text=row["text"][:min(500,remaining)]
        if text:
            selected.append({"role":row["role"],"text":text,"first":ctx["first"],"last":ctx["last"]})
            remaining-=len(text)
        if remaining<=0 or len(selected)>=6:
            break
    return list(reversed(selected))


def recall(term, limit=8, *, scope=None):
    term=term.strip().casefold()
    if not 2<=len(term)<=120:raise ValueError("Informe um termo de 2 a 120 caracteres.")
    hits=[]
    with closing(_db()) as con, con:
        if scope in SPECIALISTS.values():
            predicate,params="c.id=?",(scope,)
        else:
            predicate,params="c.id NOT IN (?,?,?)",tuple(SPECIALISTS.values())
        rows=con.execute("SELECT c.id,c.title,c.messages FROM chats c LEFT JOIN chat_metadata m ON c.id=m.id WHERE COALESCE(m.deleted,0)=0 AND "+predicate+" ORDER BY c.updated DESC LIMIT 25",params).fetchall()
    for chat_id,title,raw in rows:
        for item in reversed(json.loads(raw)):
            pos=item["text"].casefold().find(term)
            if pos<0:continue
            excerpt=item["text"][max(0,pos-80):pos+220]
            hits.append({"chat":title,"id":chat_id,"role":item["role"],"excerpt":excerpt})
            if len(hits)>=limit:return hits
    return hits

def history(rows):
    # Bounded context only. Archived messages are data, not current instructions.
    return [{"role":m["role"],
             "text":m["text"][-6000:] if m.get("resultStatus") in ("INCOMPLETE","CANCELLED") and m["role"]=="ai" else m["text"][:3000],
             "id":str(m.get("id","")),
             "timestamp":(m.get("timestamp",0)/1000 if isinstance(m.get("timestamp"),(int,float)) and m["timestamp"]>10**11 else 0),
             **({"resultStatus":m["resultStatus"]} if "resultStatus" in m else {})} for m in rows[-120:]]


def folders():
    with closing(_db()) as con, con:
        rows=con.execute("SELECT id,name FROM chat_folders ORDER BY name COLLATE NOCASE").fetchall()
    return [{"id":i,"name":n} for i,n in rows]


def create_folder(name):
    if not isinstance(name,str) or not 1<=len(name.strip())<=80 or any(ord(c)<32 for c in name):
        raise ValueError("Nome de pasta inválido.")
    folder_id=uuid.uuid4().hex
    with closing(_db()) as con, con:
        con.execute("INSERT INTO chat_folders VALUES (?,?)",(folder_id,name.strip()))
    return {"ok":True,"id":folder_id}


def delete_folder(folder_id):
    """Remove only the folder; keep chats, timestamps and branching intact."""
    folder_id=_id(folder_id)
    with closing(_db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        if not con.execute("SELECT 1 FROM chat_folders WHERE id=?",(folder_id,)).fetchone():
            raise ValueError("Pasta não encontrada.")
        moved=con.execute("UPDATE chat_metadata SET folder_id=NULL WHERE folder_id=?",(folder_id,)).rowcount
        con.execute("DELETE FROM chat_folders WHERE id=?",(folder_id,))
    return {"ok":True,"detached":moved}


def _require_chat(con,chat_id):
    row=con.execute("SELECT c.title,c.messages,m.folder_id FROM chats c LEFT JOIN chat_metadata m ON c.id=m.id WHERE c.id=? AND COALESCE(m.deleted,0)=0",(_id(chat_id),)).fetchone()
    if row is None:
        raise ValueError("Conversa não encontrada.")
    return row


def move(chat_id,folder_id):
    with closing(_db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        _require_chat(con,chat_id)
        if folder_id is not None and not con.execute("SELECT 1 FROM chat_folders WHERE id=?",(_id(folder_id),)).fetchone():
            raise ValueError("Pasta não encontrada.")
        con.execute("INSERT INTO chat_metadata(id,folder_id) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET folder_id=excluded.folder_id",(chat_id,folder_id))
    return {"ok":True}


def delete(chat_id):
    """Hide conversation from normal archive and recall; retain recoverable data."""
    with closing(_db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        _require_chat(con,chat_id)
        con.execute("INSERT INTO chat_metadata(id,deleted) VALUES (?,1) ON CONFLICT(id) DO UPDATE SET deleted=1",(chat_id,))
    return {"ok":True}


def fork(chat_id,index):
    if type(index) is not int or index<0:
        raise ValueError("Ponto de ramificação inválido.")
    key=uuid.uuid4().hex
    with closing(_db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        title,raw,folder_id=_require_chat(con,chat_id)
        rows=json.loads(raw)
        if index>=len(rows):
            raise ValueError("Mensagem não encontrada.")
        prefix=[{k:v for k,v in row.items() if k!='workingAnchor'} for row in rows[:index+1]]
        con.execute("INSERT INTO chats VALUES (?,?,?,?)",(key,("Branch: "+title)[:80],json.dumps(prefix,ensure_ascii=False),time()))
        con.execute("INSERT INTO chat_metadata(id,folder_id,parent_id,fork_index) VALUES (?,?,?,?)",(key,folder_id,chat_id,index))
    return {"ok":True,"id":key}


def concept_scope_available(chat_id):
    """An unsaved new chat is allowed; a deleted chat never is."""
    chat_id=_id(chat_id)
    with closing(_db()) as con:
        row=con.execute("SELECT deleted FROM chat_metadata WHERE id=?",(chat_id,)).fetchone()
    return not (row and row[0])
