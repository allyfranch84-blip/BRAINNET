
"""Conversation archive, separate from motor authorization and user notes."""
import sqlite3
import json
import os
import re
from pathlib import Path
from time import time
from contextlib import closing
import uuid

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

def save(chat_id, messages):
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
        ref=m.get("noteRef")
        if (m["role"]=="ai" and isinstance(ref,dict) and isinstance(ref.get("id"),str)
                and re.fullmatch(r"[a-f0-9]{32}",ref["id"]) and isinstance(ref.get("title"),str)
                and 0<len(ref["title"])<=160 and type(ref.get("revision")) is int and ref["revision"]>0
                and isinstance(ref.get("preview"),str) and len(ref["preview"])<=480):
            row["noteRef"]={k:ref[k] for k in ("id","title","revision","preview")}
        if m["role"]=="ai" and "visual" in m:
            from visual_representation import validate_visual
            try:
                row["visual"]=validate_visual(m["visual"])
            except (ValueError,TypeError,OverflowError):
                pass  # Keep textual fallback; never archive invalid visual data.
        # A user-saved numeric simulation scenario is archive data, not authority.
        # Retain the original visual and ignore unsupported or invalid state.
        state=m.get("simulationState")
        visual=row.get("visual")
        if (m["role"]=="ai" and isinstance(visual,dict) and visual.get("type")=="simulation"
                and isinstance(state,dict) and set(state)=={"version","model","params"}
                and type(state["version"]) is int and state["version"]==1 and state["model"]==visual["model"]
                and isinstance(state["params"],dict) and set(state["params"])==set(visual["params"])):
            from visual_simulation import simulation_spec
            try:
                saved=simulation_spec(visual["model"],state["params"])
                row["simulationState"]={"version":1,"model":saved["model"],"params":saved["params"]}
            except (ValueError,TypeError,OverflowError):
                pass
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
        if prior and json.loads(prior[1]) == rows:
            return {"ok":True,"title":prior[0],"changed":False}
        # Only an empty draft or the shell's single synthetic welcome is
        # suppressed. Assistant-only substantive records are valid archive data.
        welcome_only = (len(rows)==1 and rows[0]["role"]=="ai"
                        and rows[0]["text"]=="BRAINNET pronta.")
        if not prior and (not rows or welcome_only):
            return {"ok":True,"title":title,"changed":False}
        if prior and meta and meta[1]:
            title = prior[0]
        con.execute("INSERT INTO chats VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,messages=excluded.messages,updated=excluded.updated", (chat_id,title,raw,time()))
    return {"ok":True,"title":title,"changed":True}

def listing():
    with closing(_db()) as con, con:
        rows=con.execute("SELECT c.id,c.title,c.updated,m.folder_id,m.parent_id,m.fork_index FROM chats c LEFT JOIN chat_metadata m ON c.id=m.id WHERE COALESCE(m.deleted,0)=0 ORDER BY c.updated DESC,c.id").fetchall()
    return [{"id":r[0],"title":r[1],"updated":r[2],"folder_id":r[3],"parent_id":r[4],"fork_index":r[5]} for r in rows]

def load(chat_id):
    with closing(_db()) as con, con:
        chat_id=_id(chat_id)
        if con.execute("SELECT 1 FROM chat_metadata WHERE id=? AND deleted=1",(chat_id,)).fetchone():
            raise ValueError("Conversa removida.")
        row=con.execute("SELECT messages FROM chats WHERE id=?", (chat_id,)).fetchone()
    return json.loads(row[0]) if row else []

def recall(term, limit=8):
    term=term.strip().casefold()
    if not 2<=len(term)<=120:raise ValueError("Informe um termo de 2 a 120 caracteres.")
    hits=[]
    with closing(_db()) as con, con:
        rows=con.execute("SELECT c.id,c.title,c.messages FROM chats c LEFT JOIN chat_metadata m ON c.id=m.id WHERE COALESCE(m.deleted,0)=0 ORDER BY c.updated DESC LIMIT 25").fetchall()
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
             "text":m["text"][-6000:] if m.get("resultStatus")=="INCOMPLETE" and m["role"]=="ai" else m["text"][:3000],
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
        prefix=rows[:index+1]
        con.execute("INSERT INTO chats VALUES (?,?,?,?)",(key,("Branch: "+title)[:80],json.dumps(prefix,ensure_ascii=False),time()))
        con.execute("INSERT INTO chat_metadata(id,folder_id,parent_id,fork_index) VALUES (?,?,?,?)",(key,folder_id,chat_id,index))
    return {"ok":True,"id":key}


def concept_scope_available(chat_id):
    """An unsaved new chat is allowed; a deleted chat never is."""
    chat_id=_id(chat_id)
    with closing(_db()) as con:
        row=con.execute("SELECT deleted FROM chat_metadata WHERE id=?",(chat_id,)).fetchone()
    return not (row and row[0])
