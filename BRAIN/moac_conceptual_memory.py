"""MOAC.V3.1: indexed conceptual units in the existing H-MEM database.

Exact symbolic roles are authoritative for retrieval of *proposals*, not
truth. A compressed, immutable source excerpt is stored once per scope and
version; units point to character ranges. No LLM, background thread, file
reading, execution, or automatic factual promotion. The public-source
adapter is the first runtime producer; code/story units require a trusted
host to supply an abstraction proposal and source text.
"""
import hashlib
import json
import re
import sqlite3
import time
import unicodedata
import zlib
from contextlib import closing

SCHEMA="""
CREATE TABLE IF NOT EXISTS hmem_concept_sources (
 scope TEXT NOT NULL, source_id TEXT NOT NULL, kind TEXT NOT NULL,
 reference TEXT NOT NULL, label TEXT NOT NULL, digest TEXT NOT NULL,
 compressed BLOB NOT NULL, chars INTEGER NOT NULL, raw_bytes INTEGER NOT NULL,
 created REAL NOT NULL, PRIMARY KEY(scope,source_id)
);
CREATE TABLE IF NOT EXISTS hmem_concept_units (
 scope TEXT NOT NULL, unit_id TEXT NOT NULL, source_id TEXT NOT NULL,
 kind TEXT NOT NULL, roles TEXT NOT NULL, gloss TEXT NOT NULL,
 start INTEGER NOT NULL, end INTEGER NOT NULL, ordinal INTEGER NOT NULL,
 PRIMARY KEY(scope,unit_id),
 FOREIGN KEY(scope,source_id) REFERENCES hmem_concept_sources(scope,source_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS hmem_concept_roles (
 scope TEXT NOT NULL, role TEXT NOT NULL, value TEXT NOT NULL, unit_id TEXT NOT NULL,
 PRIMARY KEY(scope,role,value,unit_id),
 FOREIGN KEY(scope,unit_id) REFERENCES hmem_concept_units(scope,unit_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_hmem_concept_value ON hmem_concept_roles(scope,value,role);
CREATE TABLE IF NOT EXISTS hmem_public_source_keys (
 scope TEXT NOT NULL, lookup_key TEXT NOT NULL, source_id TEXT NOT NULL,
 PRIMARY KEY(scope,lookup_key,source_id),
 FOREIGN KEY(scope,source_id) REFERENCES hmem_concept_sources(scope,source_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS hmem_concept_provenance (
 scope TEXT NOT NULL, source_id TEXT NOT NULL, origin_scope TEXT NOT NULL,
 PRIMARY KEY(scope,source_id,origin_scope),
 FOREIGN KEY(scope,source_id) REFERENCES hmem_concept_sources(scope,source_id) ON DELETE CASCADE
);
"""
PUBLIC_SCOPE="semantic-public"
MAX_SOURCE=16000
MAX_UNITS=32
KINDS={"relation","event","purpose","state"}
SOURCE_KINDS={"public","document","code","fiction"}
ROLE=re.compile(r"[a-z][a-z0-9_]{0,31}")

def normalized(value):
    if not isinstance(value,str):raise ValueError("INVALID_CONCEPT_VALUE")
    return " ".join(unicodedata.normalize("NFC",value).casefold().split())

def _json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def _sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def _scope(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",value):
        raise ValueError("INVALID_SCOPE")
    return value

def _string(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError("INVALID_FIELD")
    return value

def _unit(proposal,text):
    if not isinstance(proposal,dict) or set(proposal)!={"kind","roles","gloss","start","end"}:
        raise ValueError("INVALID_UNIT_FIELDS")
    kind=proposal["kind"]
    if kind not in KINDS:raise ValueError("INVALID_UNIT_KIND")
    roles=proposal["roles"]
    if not isinstance(roles,dict) or not 2<=len(roles)<=12:raise ValueError("INVALID_ROLES")
    for role,value in roles.items():
        if not isinstance(role,str) or not ROLE.fullmatch(role):raise ValueError("INVALID_ROLE")
        _string(value,256)
    required={"relation":{"subject","predicate","object"},
              "event":{"actor","action"},
              "purpose":{"operation","goal"},
              "state":{"entity","state"}}[kind]
    if not required.issubset(roles):raise ValueError("MISSING_ROLE")
    start,end=proposal["start"],proposal["end"]
    if type(start) is not int or type(end) is not int or not 0<=start<end<=len(text):
        raise ValueError("INVALID_EVIDENCE_RANGE")
    gloss=_string(proposal["gloss"],384) if proposal["gloss"] else ""
    return {"kind":kind,"roles":dict(roles),"gloss":gloss,"start":start,"end":end}

def _source_text(data,digest,chars,nbytes):
    """Recover exact stored text, with the same integrity guard as evidence."""
    if (not isinstance(data,bytes) or type(chars) is not int or type(nbytes) is not int
            or not 1<=chars<=MAX_SOURCE or not 1<=nbytes<=4*MAX_SOURCE):
        raise ValueError("SOURCE_CORRUPT")
    decoder=zlib.decompressobj()
    try:
        raw=decoder.decompress(data,nbytes+1)
    except zlib.error as exc:
        raise ValueError("SOURCE_CORRUPT") from exc
    if len(raw)!=nbytes or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError("SOURCE_CORRUPT")
    try:
        text=raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("SOURCE_CORRUPT") from exc
    if len(text)!=chars or _sha(text)!=digest:
        raise ValueError("SOURCE_CORRUPT")
    return text


def _public_mentions(subjects, bodies):
    """Discover textual cross-references, not identity, entailment or analogy.

    Only known, unambiguous lexical forms in the bounded visible source set.
    References stay separate from stored relations and never authorize action.
    """
    from moac_semantic import source_forms
    aliases={}
    for key,info in subjects.items():
        for term in source_forms(info["subject"],info["alias"]):
            if len(term)>=3:
                aliases.setdefault(term,set()).add(key)
    if not aliases:return [],False
    # Include ambiguous and longer forms in matching, but abstain on them
    # rather than matching a shorter substring as a different entity.
    terms=sorted(aliases,key=lambda x:(-len(x),x))
    pattern=re.compile(r"(?<!\w)(?:"+"|".join(re.escape(x) for x in terms)+r")(?!\w)",re.I)
    edges=[];seen=set()
    for source,info in subjects.items():
        body=bodies.get(info["source_id"])
        if body is None:continue
        for match in pattern.finditer(body):
            targets=aliases.get(normalized(match.group()),set())
            if len(targets)!=1:continue
            target=next(iter(targets))
            if target==source or subjects[target]["source_id"]==info["source_id"]:continue
            key=(source,target)
            if key in seen:continue
            if len(edges)>=48:return edges,True
            seen.add(key)
            # Exact local excerpt, without paraphrase or inferred predicate.
            left=max(body.rfind(mark,0,match.start()) for mark in (".","!","?","\n"))+1
            ends=[body.find(mark,match.end()) for mark in (".","!","?","\n")]
            right=min([p+1 for p in ends if p>=0] or [len(body)])
            left=max(left,match.start()-180)
            right=min(right,match.end()+180)
            edges.append({"source":source,"target":target,"label":"mentions",
                          "status":"MENTION_CANDIDATE","origin":"PUBLIC_TEXT_MATCH",
                          "source_id":info["source_id"],"target_source_id":subjects[target]["source_id"],
                          "reference":info["reference"],"source_label":info["label"],
                          "evidence":body[left:right],"facts_verified":False})
    return edges,False


class ConceptualIndex:
    """An additive H-MEM index; source bodies are never read by role search."""
    def __init__(self,db_path, *, read_only=False):
        self.db_path=str(db_path)
        self.read_only=read_only

    def _connect(self):
        if self.read_only:
            from pathlib import Path
            return sqlite3.connect(Path(self.db_path).resolve().as_uri()+'?mode=ro',uri=True,timeout=.5)
        con=sqlite3.connect(self.db_path,timeout=.5)
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def _ensure(self,con):
        con.executescript(SCHEMA)

    def _select(self, con, sql, args):
        """Initialize legacy or empty stores only when a required table is absent."""
        try:
            return con.execute(sql, args)
        except sqlite3.OperationalError as exc:
            if self.read_only:
                raise
            if str(exc) not in {
                "no such table: hmem_concept_sources",
                "no such table: hmem_concept_units",
                "no such table: hmem_concept_roles",
            }:
                raise
        self._ensure(con)
        return con.execute(sql, args)

    def has_document_reference(self,scope,reference):
        """Read-only existence check for idempotent candidate acquisition."""
        scope=_scope(scope);reference=_string(reference,512)
        with closing(self._connect()) as con:
            try:
                return con.execute("SELECT 1 FROM hmem_concept_sources WHERE scope=? AND kind='document' AND reference=? LIMIT 1",
                                   (scope,reference)).fetchone() is not None
            except sqlite3.OperationalError as exc:
                if str(exc)=="no such table: hmem_concept_sources":return False
                raise

    def ingest(self,scope,*,kind,reference,label,text,proposals,origin_scope=None,lookup_keys=()):
        """Host-supplied proposals; ranges validate location, not meaning.

        A source version and all its units/index entries commit together.
        Repeated identical acquisition is idempotent.
        """
        scope=_scope(scope)
        if scope==PUBLIC_SCOPE and (kind!="public" or origin_scope is None):
            raise ValueError("INVALID_PUBLIC_PROVENANCE")
        if origin_scope is not None:
            origin_scope=_scope(origin_scope)
            if scope!=PUBLIC_SCOPE or kind!="public":
                raise ValueError("INVALID_PUBLIC_PROVENANCE")
        if kind not in SOURCE_KINDS:raise ValueError("INVALID_SOURCE_KIND")
        reference=_string(reference,512);label=_string(label,160)
        if not isinstance(text,str) or not 1<=len(text)<=MAX_SOURCE:
            raise ValueError("SOURCE_SIZE")
        if not isinstance(proposals,(list,tuple)) or not (0 if scope==PUBLIC_SCOPE else 1)<=len(proposals)<=MAX_UNITS:
            raise ValueError("UNIT_COUNT")
        units=[_unit(p,text) for p in proposals]
        digest=_sha(text)
        sid=_sha(_json([kind,reference,digest]))
        raw=text.encode("utf-8")
        compressed=zlib.compress(raw,6)
        added=0
        with closing(self._connect()) as con:
            self._ensure(con)
            with con:
                con.execute("BEGIN IMMEDIATE")
                con.execute("INSERT OR IGNORE INTO hmem_concept_sources VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (scope,sid,kind,reference,label,digest,compressed,len(text),len(raw),time.time()))
                if origin_scope is not None:
                    con.execute("INSERT OR IGNORE INTO hmem_concept_provenance VALUES(?,?,?)",
                                (scope,sid,origin_scope))
                if lookup_keys:
                    if scope!=PUBLIC_SCOPE or len(lookup_keys)>2:raise ValueError("INVALID_LOOKUP_KEYS")
                    con.executemany("INSERT OR IGNORE INTO hmem_public_source_keys VALUES(?,?,?)",
                        [(scope,normalized(_string(k,160)),sid) for k in lookup_keys])
                for index,u in enumerate(units):
                    uid=_sha(_json([sid,u]))
                    cur=con.execute("INSERT OR IGNORE INTO hmem_concept_units VALUES(?,?,?,?,?,?,?,?,?)",
                        (scope,uid,sid,u["kind"],_json(u["roles"]),u["gloss"],u["start"],u["end"],index))
                    if not cur.rowcount:continue
                    added+=1
                    con.executemany("INSERT INTO hmem_concept_roles VALUES(?,?,?,?)",
                        [(scope,r,normalized(v),uid) for r,v in u["roles"].items()
                         if not r.endswith("_surface") and r!="predicate"])
        return {"source_id":sid,"added":added,"units":len(units),
                "original_bytes":len(raw),"compressed_bytes":len(compressed),
                "status":"PROPOSED","facts_verified":False}

    def query(self,scope,value,*,role=None,limit=16,source_kind=None):
        """Indexed exact-role lookup across sources. Does not decompress pages."""
        scope=_scope(scope);value=normalized(_string(value,256))
        if type(limit) is not int or not 1<=limit<=32:raise ValueError("INVALID_LIMIT")
        if role is not None and (not isinstance(role,str) or not ROLE.fullmatch(role)):
            raise ValueError("INVALID_ROLE")
        if source_kind is not None and source_kind not in SOURCE_KINDS:
            raise ValueError("INVALID_SOURCE_KIND")
        sql=("SELECT DISTINCT u.unit_id,u.source_id,u.kind,u.roles,u.gloss,u.start,u.end,"
             "s.kind,s.reference,s.label,s.digest,s.created,u.ordinal "
             "FROM hmem_concept_roles r JOIN hmem_concept_units u "
             "ON r.scope=u.scope AND r.unit_id=u.unit_id JOIN hmem_concept_sources s "
             "ON s.scope=u.scope AND s.source_id=u.source_id WHERE r.scope=? AND r.value=?")
        args=[scope,value]
        if role is not None:sql+=" AND r.role=?";args.append(role)
        if source_kind is not None:sql+=" AND s.kind=?";args.append(source_kind)
        sql+=" ORDER BY s.created DESC,u.ordinal ASC,u.unit_id ASC LIMIT ?";args.append(limit)
        with closing(self._connect()) as con:
            rows=self._select(con,sql,args).fetchall()
        return [{"unit_id":r[0],"source_id":r[1],"kind":r[2],"roles":json.loads(r[3]),
                 "gloss":r[4],"start":r[5],"end":r[6],"source_kind":r[7],
                 "reference":r[8],"label":r[9],"digest":r[10],"status":"PROPOSED",
                 "facts_verified":False} for r in rows]

    def recall_evidenced(self, scope, value, *, role, limit=16, source_kind=None):
        """Shared read-only retrieval of scoped, source-attributed proposals.

        Exact normalized role matches are candidates, not sense identity.
        Use one extra row to disclose truncation. Missing/corrupt evidence
        fails closed; no writes, inferred facts or execution authorization.
        """
        if not self.read_only:
            raise ValueError("READ_ONLY_REQUIRED")
        if type(limit) is not int or not 1 <= limit <= 31:
            raise ValueError("INVALID_LIMIT")
        if not isinstance(role, str) or role == "predicate" or role.endswith("_surface"):
            raise ValueError("INVALID_INDEXED_ROLE")
        rows = self.query(scope, value, role=role, limit=limit + 1,
                          source_kind=source_kind)
        truncated = len(rows) > limit
        candidates = []
        for row in rows[:limit]:
            excerpt = self.evidence(scope, row["unit_id"])
            if not isinstance(excerpt, str) or not excerpt:
                raise ValueError("EVIDENCE_UNAVAILABLE")
            candidates.append({**row, "scope": scope, "evidence": excerpt,
                               "identity_verified": False, "facts_verified": False,
                               "execution_authorized": False})
        return {"scope": scope, "role": role, "value": normalized(value),
                "status": "TRUNCATED" if truncated else
                          ("CANDIDATES" if candidates else "NO_MATCH"),
                "truncated": truncated, "candidates": candidates,
                "identity_verified": False, "facts_verified": False,
                "execution_authorized": False}

    def review_document_relations(self,scope,*,limit,check):
        """Complete bounded snapshot of AC-01 document relations in one scope.
        None means window overflow, never absence of relations. Read-only.
        """
        scope=_scope(scope)
        if not self.read_only or scope==PUBLIC_SCOPE or type(limit) is not int or not 1<=limit<=48:
            raise ValueError("INVALID_REVIEW")
        check()
        with closing(self._connect()) as con:
            con.execute("PRAGMA busy_timeout=10")
            con.execute("BEGIN")
            rows=con.execute("SELECT u.unit_id,u.roles,u.start,u.end,s.source_id,s.reference,s.label,s.compressed,s.digest,s.chars,s.raw_bytes "
                "FROM hmem_concept_units u JOIN hmem_concept_sources s ON u.scope=s.scope AND u.source_id=s.source_id "
                "WHERE u.scope=? AND u.kind='relation' AND s.kind='document' AND substr(s.reference,1,5)='ac01:' "
                "ORDER BY u.unit_id LIMIT ?",(scope,limit+1)).fetchall()
            check()
            if len(rows)>limit:return None
            bodies={};out=[]
            for uid,raw,start,end,sid,reference,label,compressed,digest,chars,nbytes in rows:
                check()
                if sid not in bodies:bodies[sid]=_source_text(compressed,digest,chars,nbytes)
                body=bodies[sid]
                if not 0<=start<end<=len(body):raise ValueError("SOURCE_CORRUPT")
                out.append(dict(unit_id=uid,roles=json.loads(raw),source_id=sid,
                                reference=reference,label=label,evidence=body[start:end]))
            check()
            return out

    def query_relations_by_subjects(self,scope,subjects,*,source_kind,reference,limit=32):
        """Indexed, bounded lookup of source-attributed relation proposals.

        Planning reads must not initialize or migrate a store. Match candidate
        mentions by exact normalized subject role, never infer sense identity.
        """
        scope=_scope(scope)
        if not self.read_only:
            raise ValueError("READ_ONLY_REQUIRED")
        if not isinstance(subjects,(list,tuple)) or len(subjects)>640:
            raise ValueError("INVALID_SUBJECTS")
        if source_kind not in SOURCE_KINDS:
            raise ValueError("INVALID_SOURCE_KIND")
        reference=_string(reference,2048)
        if type(limit) is not int or not 1<=limit<=32:
            raise ValueError("INVALID_LIMIT")
        keys=tuple(dict.fromkeys(normalized(_string(v,256)) for v in subjects))
        if not keys:
            return []
        sql=("SELECT u.unit_id,u.roles,s.reference,s.source_id FROM hmem_concept_roles r "
             "JOIN hmem_concept_units u ON r.scope=u.scope AND r.unit_id=u.unit_id "
             "JOIN hmem_concept_sources s ON u.scope=s.scope AND u.source_id=s.source_id "
             "WHERE r.scope=? AND r.role='subject' AND u.kind='relation' "
             "AND s.kind=? AND s.reference=? AND r.value IN ("+
             ",".join("?" for _ in keys)+") "
             "ORDER BY length(r.value) DESC,s.created DESC,u.ordinal,u.unit_id LIMIT ?")
        with closing(self._connect()) as con:
            rows=con.execute(sql,(scope,source_kind,reference,*keys,limit)).fetchall()
        return [{"unit_id":r[0],"roles":json.loads(r[1]),"reference":r[2],
                 "source_id":r[3],"facts_verified":False} for r in rows]

    def graph(self,scope,limit=160):
        """Read-only projection of stored abstractions, never proof of facts."""
        scope=_scope(scope)
        if type(limit) is not int or not 1<=limit<=250:raise ValueError("INVALID_LIMIT")
        # Inspection must not create or migrate an empty database.
        from pathlib import Path
        path=Path(self.db_path).resolve()
        if not path.is_file():
            return {'nodes':[],'edges':[],'truncated':False,'scope':'active_chat','facts_verified':False,'store_state':'MISSING'}
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.5)) as con:
            tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'hmem_concept_units','hmem_concept_sources'}<=tables:
                return {'nodes':[],'edges':[],'truncated':False,'scope':'active_chat','facts_verified':False,'store_state':'NO_INDEX'}
            rows=con.execute("SELECT u.unit_id,u.kind,u.roles,s.kind,s.label,s.reference,s.created,s.source_id,u.start,u.end,u.gloss "
                "FROM hmem_concept_units u JOIN hmem_concept_sources s "
                "ON u.scope=s.scope AND u.source_id=s.source_id WHERE u.scope=? "
                "ORDER BY s.created DESC,u.ordinal LIMIT ?",(scope,limit+1)).fetchall()
            bodies={};body_errors=0;association_truncated=False
            if scope==PUBLIC_SCOPE:
                from moac_semantic import PUBLIC_URL
                source_ids=list(dict.fromkeys(r[7] for r in rows[:limit]
                    if r[1] in ('relation','state') and r[3]=='public' and PUBLIC_URL.fullmatch(r[5])))
                association_truncated=len(source_ids)>24
                for sid in source_ids[:24]:
                    row=con.execute("SELECT compressed,digest,chars,raw_bytes FROM hmem_concept_sources "
                                    "WHERE scope=? AND source_id=?",(scope,sid)).fetchone()
                    if row is None:continue
                    try:bodies[sid]=_source_text(*row)
                    except (ValueError,TypeError,zlib.error):body_errors+=1
        nodes={};edges=[];subjects={};profiles={};explicit=[];category_groups={}
        from moac_semantic import public_value_kind, PUBLIC_QUALIFIED
        def node(value,kind,namespace=None):
            identity=[scope,kind,normalized(value)]
            if namespace is not None:identity.append(namespace)
            key="concept:"+_sha(_json(identity))
            nodes.setdefault(key,{'id':key,'label':value,'kind':kind,'layer':'durable','status':'STORED_PROPOSAL'})
            return key
        for uid,kind,raw,source_kind,label,reference,created,sid,start,end,gloss in rows[:limit]:
            roles=json.loads(raw)
            # Public labels are provisional source-scoped identities, not
            # established senses. Descriptive objects are literal values.
            if kind=='relation':
                if scope==PUBLIC_SCOPE and source_kind=='public':
                    s=node(roles['subject'],'sense_candidate',sid)
                    o=node(roles['object'],'relation_value',s)
                    nodes[s].update({'status':'SOURCE_SENSE_CANDIDATE','source_id':sid})
                    if roles['predicate']=='is_a':
                        nodes[s].setdefault('definition',roles['object'])
                        span=bodies[sid][start:end] if sid in bodies and 0<=start<end<=len(bodies[sid]) else ''
                        if (span and roles.get('polarity','positive')=='positive' and not roles.get('qualifier')
                                and not PUBLIC_QUALIFIED.search(span) and public_value_kind('is_a',roles['object'])=='category'):
                            categories=nodes[s].setdefault('category_candidates',[])
                            if roles['object'] not in categories:categories.append(roles['object'])
                            category_groups.setdefault(roles['object'],{}).setdefault(normalized(label),(s,sid,uid,reference,span))
                    if sid in bodies:
                        subjects[s]={'subject':roles['subject'],'alias':roles.get('alias',''),
                                     'source_id':sid,'reference':reference,'label':label}
                        if 0<=start<end<=len(bodies[sid]):
                            span=bodies[sid][start:end]
                            if public_value_kind(roles['predicate'],roles['object'])!='description' and not PUBLIC_QUALIFIED.search(span) and roles.get('polarity','positive')=='positive' and not roles.get('qualifier'):
                                explicit.append((s,roles['object'],roles['predicate'],uid,span))
                else:
                    s=node(roles['subject'],'concept');o=node(roles['object'],'concept')
                edges.append({'source':s,'target':o,'label':roles['predicate'],'status':'PROPOSED',
                              'evidence_id':uid,'origin':source_kind,'reference':reference,
                              'source_label':label,'timestamp':created,'event_kind':'SOURCE_STORED'})
            elif scope==PUBLIC_SCOPE and source_kind=='public' and kind=='state' and roles.get('state')=='public_study_proposal':
                s=node(roles['entity'],'sense_candidate',sid)
                nodes[s].update({'status':'SOURCE_SENSE_CANDIDATE','source_id':sid})
                if sid in bodies:
                    subjects.setdefault(s,{'subject':roles['entity'],'alias':'','source_id':sid,'reference':reference,'label':label})
                    profile=profiles.setdefault(s,{'source_id':sid,'title':label,'url':reference,'claims':[]})
                    if 0<=start<end<=len(bodies[sid]):
                        span=bodies[sid][start:end]
                        # Keep proposals visible, but don't feed long/qualified
                        # fragments into cross-source affinity and abstraction.
                        if public_value_kind('facet:'+roles['facet'],roles['value'])!='description' and not PUBLIC_QUALIFIED.search(span):
                            profile['claims'].append({'facet':roles['facet'],'value':roles['value'],'unit_id':uid,
                                                       'evidence':span,'claim':gloss})
                        if roles['facet']=='domain':
                            domains=nodes[s].setdefault('domains',[])
                            value=normalized(roles['value'])
                            if value not in domains:domains.append(value)
                        if roles['facet']=='definition' and gloss:
                            nodes[s].setdefault('definition',gloss)
                o=node(roles['value'],'relation_value',s)
                edges.append({'source':s,'target':o,'label':roles['facet'],'status':'STUDY_PROPOSAL',
                              'evidence_id':uid,'origin':'PUBLIC_STUDY_UNVERIFIED','reference':reference,
                              'source_label':label,'timestamp':created,'event_kind':'SOURCE_STORED'})
            else:
                hub=node(uid,kind);nodes[hub]['label']=kind+': '+label
                for role,value in roles.items():
                    if role.endswith('_surface'):continue
                    edges.append({'source':hub,'target':node(value,'concept'),'label':role,'status':'PROPOSED',
                                  'evidence_id':uid,'origin':source_kind,'reference':reference,
                                  'source_label':label,'timestamp':created,'event_kind':'SOURCE_STORED'})
        mentions,mention_limited=_public_mentions(subjects,bodies) if scope==PUBLIC_SCOPE else ([],False)
        edges.extend(mentions)
        # Exact lexical object resolution proposes a target, not identity.
        # Preserve literal object nodes for detailed inspection; never merge senses.
        if subjects:
            from moac_semantic import source_forms,canonical
            aliases={}
            for ident,info in subjects.items():
                for term in source_forms(info['subject'],info['alias']):
                    aliases.setdefault(term,set()).add(ident)
            targets=set()
            for source,obj,predicate,uid,span in explicit:
                matches=aliases.get(canonical(obj),set())
                if len(matches)!=1:continue
                target=next(iter(matches))
                if target==source:continue
                key=(source,target,predicate)
                if key in targets:continue
                targets.add(key)
                edges.append({'source':source,'target':target,'label':predicate,
                    'status':'RELATION_TARGET_CANDIDATE','origin':'PUBLIC_RELATION_LEXICAL_TARGET',
                    'evidence_id':uid,'reference':subjects[source]['reference'],
                    'target_reference':subjects[target]['reference'],'evidence':span,'facts_verified':False})
                if len(targets)>=48:break
        # A shared explicit class is a candidate grouping, not identity.
        # Derived on read from separate original source units; no new store.
        for value,group in sorted(category_groups.items(),key=lambda item:(-len(item[1]),item[0]))[:24]:
            members=list(group.values())[:12]
            if len({m[1] for m in members})<2:continue
            hub='category:'+_sha(_json([PUBLIC_SCOPE,value]))
            nodes[hub]={'id':hub,'label':value,'kind':'shared_facet_candidate','layer':'derived',
                        'status':'CATEGORY_CANDIDATE','definition':'Categoria explícita compartilhada; não é identidade verificada.',
                        'facts_verified':False,'support_count':len(members)}
            for subject,sid,uid,reference,span in members:
                edges.append({'source':subject,'target':hub,'label':'categoria candidata',
                              'status':'SHARED_FACET_CANDIDATE','layer':'derived',
                              'origin':'PUBLIC_CATEGORY_SHARED','reference':reference,
                              'evidence_id':uid,'evidence':span,'facts_verified':False})
        associations=[];hubs=[]
        if profiles:
            from moac_public_study import map_associations,shared_facet_hubs
            associations=map_associations(profiles)
            edges.extend(associations)
            hubs,hub_edges=shared_facet_hubs(profiles)
            for n in hubs:nodes[n['id']]=n
            edges.extend(hub_edges)
        if scope==PUBLIC_SCOPE:
            from memory_maintenance import projected_edges
            for edge in projected_edges(ConceptualIndex(self.db_path,read_only=True),list(nodes.values())):
                if edge['status']!='COMPOSITION_QUESTION':
                    edges.append(edge)
                    continue
                # Display a persistent hypothesis as its own derived node,
                # never a source sense or learned fact. Both premise links
                # carry the same original evidence and test.
                hub=edge['composition_id']
                nodes[hub]={'id':hub,'label':edge['composition_label'],
                            'kind':'composition_candidate','layer':'derived',
                            'status':'COMPOSITION_QUESTION','definition':edge['test'],
                            'facts_verified':False,'identity_verified':False}
                edges.extend(({**edge,'target':hub},{**edge,'source':hub}))
        return {'nodes':list(nodes.values()),'edges':edges,
                'truncated':len(rows)>limit or association_truncated or mention_limited,
                'scope':'active_chat','facts_verified':False,'store_state':'READY',
                'association_count':len(mentions),'semantic_association_count':len(associations),'shared_facet_count':len(hubs),'association_source_errors':body_errors}

    def evidence(self,scope,unit_id):
        """Exact span recovery, bounded source decompression and integrity check."""
        scope=_scope(scope)
        if not isinstance(unit_id,str) or not re.fullmatch(r"[0-9a-f]{64}",unit_id):
            raise ValueError("INVALID_UNIT_ID")
        with closing(self._connect()) as con:
            row=self._select(con,
                "SELECT s.compressed,s.digest,s.chars,s.raw_bytes,u.start,u.end "
                "FROM hmem_concept_units u JOIN hmem_concept_sources s "
                "ON s.scope=u.scope AND s.source_id=u.source_id WHERE u.scope=? AND u.unit_id=?",
                (scope,unit_id)).fetchone()
        if row is None:return None
        data,digest,chars,nbytes,start,end=row
        text=_source_text(data,digest,chars,nbytes)
        if not 0<=start<end<=chars:raise ValueError("SOURCE_CORRUPT")
        return text[start:end]

    def delete_scope(self,scope):
        if scope==PUBLIC_SCOPE:
            raise ValueError("PUBLIC_SCOPE_REQUIRES_EXPLICIT_POLICY")
        with closing(self._connect()) as con:
            self._ensure(con)
            with con:
                con.execute("DELETE FROM hmem_concept_sources WHERE scope=?",(_scope(scope),))
                from wave_av_memory import delete_scope_receipts
                delete_scope_receipts(con,scope)

    def ingest_public(self,scope,source,candidates,*,origin_scope=None):
        from moac_semantic import SOURCE_ORIGIN,valid_public_record,canonical
        if not valid_public_record(source):raise ValueError("INVALID_PUBLIC_SOURCE")
        url=source["url"];body=source["extract"];title=source["title"]
        proposals=[]
        for c in candidates[:8]:
            if c.source!=SOURCE_ORIGIN or c.source_url!=url or c.source_title!=title or c.relation.negative:
                continue
            span=c.source_span
            if not span:continue
            start=body.find(span)
            if start<0:continue
            r=c.relation
            roles={"subject":r.subject,"predicate":r.predicate,
                   "object":r.object,"subject_surface":c.subject_surface,"object_surface":c.object_surface}
            if c.source_alias:roles["alias"]=c.source_alias
            proposals.append({"kind":"relation","roles":roles,
                "gloss":"","start":start,"end":start+len(span)})
        keys=[canonical(title)]
        alias=source.get("resolved_from")
        if source.get("identity_resolution")=="MEDIAWIKI_REDIRECT" and isinstance(alias,str) and 1<=len(alias)<=160:
            keys.append(canonical(alias))
        return self.ingest(scope,kind="public",reference=url,label=title,text=body,
                           proposals=proposals,origin_scope=origin_scope,lookup_keys=keys if scope==PUBLIC_SCOPE else ())

    def public_entity_mentions(self, request):
        """Bounded lexical nomination from the existing public source-key index.

        Source versions remain distinct. A mention is not a resolved identity.
        Read only, no schema initialization, private scope, or network lookup.
        """
        from pathlib import Path
        from moac_semantic import PUBLIC_URL

        def result(status, candidates=()):
            return {'status': status, 'candidates': list(candidates),
                    'identity_verified': False, 'facts_verified': False,
                    'action_authorized': False}

        if not self.read_only:
            raise ValueError('READ_ONLY_REQUIRED')
        if not isinstance(request, str) or not 1 <= len(request) <= 1800:
            return result('INVALID_REQUEST')
        words = ''.join(c if c.isalnum() else ' ' for c in normalized(request)).split()
        if not words:
            return result('NO_MATCH')
        if len(words) > 80:
            return result('SEARCH_INCOMPLETE')
        keys = tuple(dict.fromkeys(' '.join(words[i:i+n])
                    for n in range(1, min(8, len(words)) + 1)
                    for i in range(len(words)-n+1)
                    if len(' '.join(words[i:i+n])) <= 160))
        if not keys:
            return result('NO_MATCH')
        if not Path(self.db_path).is_file():
            return result('NOT_INITIALIZED')
        with closing(self._connect()) as con:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'hmem_public_source_keys', 'hmem_concept_sources'} <= tables:
                return result('INDEX_UNAVAILABLE')
            sql = ("SELECT s.source_id,s.reference,s.label,s.compressed,s.digest,s.chars,s.raw_bytes,"
                   "MIN(k.lookup_key) FROM hmem_public_source_keys k JOIN hmem_concept_sources s "
                   "ON k.scope=s.scope AND k.source_id=s.source_id "
                   "WHERE k.scope=? AND s.kind='public' AND k.lookup_key IN (" +
                   ','.join('?' for _ in keys) + ") GROUP BY s.source_id ORDER BY s.source_id LIMIT 5")
            rows = con.execute(sql, (PUBLIC_SCOPE, *keys)).fetchall()
            if len(rows) > 4:
                return result('SEARCH_INCOMPLETE')
            candidates = []
            for sid, url, title, data, digest, chars, nbytes, key in rows:
                if not isinstance(url, str) or not PUBLIC_URL.fullmatch(url):
                    return result('EVIDENCE_UNAVAILABLE')
                if not isinstance(title, str) or not 1 <= len(title) <= 160:
                    return result('EVIDENCE_UNAVAILABLE')
                try:
                    body = _source_text(data, digest, chars, nbytes)
                except (ValueError, TypeError, zlib.error):
                    return result('EVIDENCE_UNAVAILABLE')
                candidates.append({'source_id': sid, 'reference': url, 'title': title,
                    'matched_key': key, 'digest': digest, 'excerpt': body[:240],
                    'excerpt_truncated': len(body) > 240, 'origin': 'PUBLIC_SOURCE_MENTION',
                    'identity_verified': False, 'facts_verified': False,
                    'execution_authorized': False})
        return result('CANDIDATES' if candidates else 'NO_MATCH', candidates)

    def public_identity_keys(self,term,*,limit=64):
        """Bounded indexed nomination over persistent public source keys.

        No alias insertion, no private data, no interpretation of homonyms.
        Overflow returns no candidates rather than pretending search was complete.
        """
        from moac_semantic import canonical
        if not self.read_only:raise ValueError("READ_ONLY_REQUIRED")
        if type(limit) is not int or not 1<=limit<=64:raise ValueError("INVALID_LIMIT")
        key=canonical(_string(term,100))
        if not key:return {'status':'NO_MATCH','keys':[]}
        with closing(self._connect()) as con:
            tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'hmem_public_source_keys' not in tables:return {'status':'INDEX_UNAVAILABLE','keys':[]}
            # Exact title/redirect and qualified titles first. A qualified
            # title is a candidate sense, not a universal alias.
            prefix=key+' ('
            rows=con.execute("SELECT DISTINCT lookup_key FROM hmem_public_source_keys "
                "WHERE scope=? AND (lookup_key=? OR (lookup_key>=? AND lookup_key<?)) "
                "ORDER BY lookup_key LIMIT ?",(PUBLIC_SCOPE,key,prefix,prefix+'\U0010ffff',limit+1)).fetchall()
            if len(rows)>limit:return {'status':'SEARCH_INCOMPLETE','keys':[]}
            if rows:return {'status':'EXACT_OR_QUALIFIED','keys':[r[0] for r in rows]}
            # Bounded prefix neighborhood for spelling candidates only.
            # Cannot rule out other senses or first-letter spelling errors.
            if len(key)<4:return {'status':'NO_MATCH','keys':[]}
            prefix=key[0]
            rows=con.execute("SELECT DISTINCT lookup_key FROM hmem_public_source_keys "
                "WHERE scope=? AND lookup_key>=? AND lookup_key<? "
                "AND length(lookup_key) BETWEEN ? AND ? ORDER BY lookup_key LIMIT ?",
                (PUBLIC_SCOPE,prefix,prefix+'\U0010ffff',max(1,len(key)-2),len(key)+2,limit+1)).fetchall()
            # Include longer qualified titles with a similar base token only
            # if the same bounded neighborhood has enough capacity.
            qualified=con.execute("SELECT DISTINCT lookup_key FROM hmem_public_source_keys "
                "WHERE scope=? AND lookup_key>=? AND lookup_key<? "
                "AND instr(lookup_key,' (') BETWEEN ? AND ? ORDER BY lookup_key LIMIT ?",
                (PUBLIC_SCOPE,prefix,prefix+'\U0010ffff',max(2,len(key)-1),len(key)+3,limit+1)).fetchall()
            keys=sorted({r[0] for r in rows+qualified})
            if len(keys)>limit:return {'status':'SEARCH_INCOMPLETE','keys':[]}
            return {'status':'SPELLING_CANDIDATES' if keys else 'NO_MATCH','keys':keys}

    def public_sources(self,subject,*,strict=False):
        """Exact indexed source retrieval, independent of extracted relations.
        Read only; old databases without the new index remain readable.
        """
        from pathlib import Path
        from moac_semantic import canonical,PUBLIC_URL
        path=Path(self.db_path).resolve()
        if not path.is_file():return ()
        key=canonical(subject)
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=.5)) as con:
            tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "hmem_concept_sources" not in tables:return ()
            cols="s.source_id,s.reference,s.label,s.compressed,s.digest,s.chars,s.raw_bytes"
            base=" FROM hmem_concept_sources s WHERE s.scope=? AND s.kind='public'"
            args=[PUBLIC_SCOPE]
            if "hmem_public_source_keys" in tables:
                base+=" AND (EXISTS (SELECT 1 FROM hmem_public_source_keys k WHERE k.scope=s.scope AND k.source_id=s.source_id AND k.lookup_key=?) OR s.label=? COLLATE NOCASE)"
                args.extend((key,subject))
            else:
                base+=" AND s.label=? COLLATE NOCASE"
                args.append(subject)
            rows=con.execute("SELECT "+cols+base+" ORDER BY s.created DESC LIMIT 5",args).fetchall()
            if len(rows)>4:
                if strict:raise ValueError('PUBLIC_SOURCE_WINDOW_LIMIT')
                return ()
            out=[]
            for sid,url,label,data,digest,chars,nbytes in rows:
                if not PUBLIC_URL.fullmatch(url):
                    if strict:raise ValueError('PUBLIC_SOURCE_EVIDENCE_INVALID')
                    continue
                try:body=_source_text(data,digest,chars,nbytes)
                except (ValueError,TypeError,zlib.error):
                    if strict:raise ValueError('PUBLIC_SOURCE_EVIDENCE_INVALID')
                    continue
                units=con.execute("SELECT roles,gloss,start,end FROM hmem_concept_units WHERE scope=? AND source_id=? AND kind='state' ORDER BY ordinal LIMIT 12",(PUBLIC_SCOPE,sid)).fetchall()
                claims=[]
                for raw,gloss,start,end in units:
                    roles=json.loads(raw)
                    if roles.get("state")!="public_study_proposal" or not 0<=start<end<=len(body):continue
                    claims.append({"facet":roles["facet"],"value":roles["value"],"claim":gloss,"evidence":body[start:end]})
                out.append({"source_id":sid,"title":label,"url":url,"extract":body,"claims":claims})
        return tuple(out)

    def ingest_public_study(self,source,claims,*,origin_scope):
        from moac_public_study import proposals
        from moac_semantic import canonical
        units=proposals(source,claims)
        if not units:raise ValueError("NO_GROUNDED_STUDY")
        keys=[canonical(source["title"])]
        alias=source.get("resolved_from")
        if source.get("identity_resolution")=="MEDIAWIKI_REDIRECT" and isinstance(alias,str) and 1<=len(alias)<=160:
            keys.append(canonical(alias))
        return self.ingest(PUBLIC_SCOPE,kind="public",reference=source["url"],label=source["title"],
                           text=source["extract"],proposals=units,origin_scope=origin_scope,lookup_keys=keys)

    def _public_candidates(self,scope,rows,relation_scope):
        from abstract_understanding import Relation
        from moac_semantic import Candidate,SOURCE_ORIGIN
        out=[]
        for row in rows:
            if row["kind"]!="relation":continue
            roles=row["roles"]
            try:
                evidence=self.evidence(scope,row["unit_id"])
                if not evidence:continue
                rel=Relation(roles["subject"],roles["predicate"],roles["object"],relation_scope)
                out.append(Candidate(rel,roles["subject_surface"],roles["object_surface"],
                    SOURCE_ORIGIN,evidence,row["reference"],row["label"],roles.get("alias","")))
            except (ValueError,KeyError,zlib.error):continue
            if len(out)>=8:break
        return tuple(out)

    def recall_public(self,scope,subject,relation_scope):
        from moac_semantic import canonical
        rows=self.query(scope,canonical(subject),role="subject",source_kind="public",limit=16)
        if not rows:rows=self.query(scope,canonical(subject),role="alias",source_kind="public",limit=16)
        if not rows:return ()
        # Preserve the existing fast path: one source version, not a claim
        # that all versions or identical labels are semantically equivalent.
        newest=rows[0]["source_id"]
        return self._public_candidates(scope,[row for row in rows if row["source_id"]==newest],relation_scope)

    def recall_public_evidence(self,scope,subject,relation_scope,*,max_sources=4):
        """Bounded multi-version inspection for future sense/analogy learning.

        Returns distinct source_id groups, with verified excerpt integrity,
        not verified truth or independent corroboration. An empty result is
        not proof of absence. At most 32 exact-role hits are scanned per role.
        This path is separate from the latency-sensitive ordinary composer.
        """
        from moac_semantic import canonical
        if type(max_sources) is not int or not 1<=max_sources<=4:
            raise ValueError("INVALID_SOURCE_LIMIT")
        value=canonical(subject)
        # Subject matches precede aliases; both remain attributable.
        rows=self.query(scope,value,role="subject",source_kind="public",limit=32)
        rows+=self.query(scope,value,role="alias",source_kind="public",limit=32)
        groups={};seen=set()
        for row in rows:
            if row["unit_id"] in seen:continue
            seen.add(row["unit_id"])
            key=row["source_id"]
            if key not in groups:
                if len(groups)>=max_sources:continue
                groups[key]=[]
            if len(groups[key])<8:groups[key].append(row)
        out=[]
        for sid,group in groups.items():
            candidates=self._public_candidates(scope,group,relation_scope)
            if candidates:
                out.append({"source_id":sid,"reference":group[0]["reference"],
                            "label":group[0]["label"],"candidates":candidates,
                            "facts_verified":False})
        return tuple(out)

def packed_signature(units,vsa):
    """Bounded associative hint using existing FHRR and QFHRR masked format.

    Quantization is lossy; never decode facts from this vector. No per-unit
    dense vector is persisted. Intended for calibration of aggregate indexes.
    """
    import numpy as np
    from qfhrr_core import QFHRRHyperdimensionalEngine
    if not 1<=len(units)<=32:raise ValueError("SIGNATURE_SIZE")
    vectors=[]
    for u in units:
        roles=u["roles"]
        pairs=[vsa.bind(vsa.generate_vector("MRC:role:"+r),
                        vsa.generate_vector("MRC:value:"+normalized(v)))
               for r,v in sorted(roles.items()) if not r.endswith("_surface")]
        vectors.append(vsa.bundle(pairs))
    dense=vsa.bundle(vectors)
    phases=np.rint(np.angle(dense)*8/(2*np.pi)).astype(np.int16)%8
    return QFHRRHyperdimensionalEngine(dimension=vsa.dim).pack_masked_v2(
        phases,np.ones(vsa.dim,dtype=bool))
