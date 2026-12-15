"""MOAC.1 — bounded event admission, not a second resource controller.

Only receipts from existing task paths are observed. No sensor, network, model,
thread, sleep, persistence, authority, factual promotion or worker is started.
The queue is a session-local catalog of candidates for subsequent learning.
"""
from collections import OrderedDict, Counter
from dataclasses import dataclass, replace
from threading import RLock
import hashlib
import hmac
import os
import re
import time

KINDS = frozenset(("TEXT", "VISUAL", "DECLARATION", "FAILURE", "PERCEPTION", "AUDIO", "MOTOR"))
FAILURES = frozenset(("ACTION_BLOCKED", "UNAVAILABLE", "TARGET_REQUIRED",
    "TARGET_CHANGED", "GOAL_UNVERIFIED", "BUDGET_EXHAUSTED", "FAILED_FACTUAL",
    "VISUAL_INVALID", "VISUAL_INCOMPLETE", "INCOMPLETE", "ERROR", "SOURCE_IDENTITY_UNCONFIRMED"))
VISUAL_TYPES = frozenset(("scene","assembly","diagram","bar_chart","line_chart",
                          "pie_chart","simulation","monitor_map","monitor_layout","layout"))
MAX_CONTENT = 4096
MAX_QUEUE = 64
MAX_SEEN = 256

def _tag(value, fallback="UNKNOWN"):
    return value if isinstance(value,str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}",value) else fallback

def _int(value):
    return value if type(value) is int and 0 <= value <= 10**9 else None

@dataclass(frozen=True)
class CognitiveEvent:
    event_id: str
    kind: str
    status: str
    source: str
    digest: str
    inference_calls: int | None = None
    structural_kind: str = ""
    reported_goal: bool = False

    def __post_init__(self):
        if not isinstance(self.event_id,str) or not re.fullmatch(r"[a-f0-9]{32}",self.event_id):
            raise ValueError("Invalid event identity")
        if self.kind not in KINDS or _tag(self.status)!=self.status:
            raise ValueError("Invalid event kind/status")
        if self.source not in ("TASK_RECEIPT","ARTIFACT_RECEIPT","DECLARATION_RECEIPT","FAILURE_RECEIPT","SENSOR_RECEIPT"):
            raise ValueError("Invalid source")
        if not isinstance(self.digest,str) or not re.fullmatch(r"[a-f0-9]{64}",self.digest):
            raise ValueError("Invalid digest")
        if self.inference_calls is not None and _int(self.inference_calls) is None:
            raise ValueError("Invalid inference count")
        if self.structural_kind and self.structural_kind not in VISUAL_TYPES:
            raise ValueError("Invalid structural type")
        if type(self.reported_goal) is not bool:
            raise ValueError("Invalid goal report")

class CognitiveFocus:
    """Bounded decision-only gate; no claims of semantic similarity.

    HMAC keys live in RAM. Exact short content repeat detection only; long
    content is not hashed and uses task identity. Never retain raw content or
    expose digests in status. A receipt is not proof of a fact or goal.
    """
    def __init__(self, *, capacity=MAX_QUEUE, clock=time.monotonic, durable_public=None):
        if type(capacity) is not int or not 1<=capacity<=MAX_QUEUE:
            raise ValueError("Invalid capacity")
        self.capacity=capacity
        self.clock=clock
        self._key=os.urandom(32)
        self._queue=OrderedDict()
        self._candidates={}
        self._seen=OrderedDict()
        self._stats=Counter()
        self._semantic_stats=Counter()
        self._last_semantic="NOT_ATTEMPTED"
        self._lock=RLock()
        self._durable_public=durable_public

    def _digest(self, kind, status, value, task_id):
        # Bounded canonicalization: only complete short strings; no sampling
        # presented as full identity. No prompt, screen, audio or DOM input.
        text=value if isinstance(value,str) and 0<len(value)<=MAX_CONTENT else task_id
        return hmac.new(self._key,(kind+"\0"+status+"\0"+text).encode("utf-8",errors="replace"),hashlib.sha256).hexdigest()

    def _event(self, task_id, kind, status, source, value, calls, visual="",goal=False):
        ident=self._digest(kind,"EVENT",task_id,task_id)[:32]
        return CognitiveEvent(ident,kind,status,source,self._digest(kind,status,value,task_id),calls,visual,goal)

    def _semantic_note(self, reason, report=None):
        with self._lock:
            self._last_semantic=reason
            self._semantic_stats[reason]+=1
            if report:
                for name in ("sentences","unsupported","unresolved","filtered",
                             "sources_examined","sources_with_candidates","sources_duplicate","sources_outside_budget"):
                    self._semantic_stats[name]+=report.get(name,0)

    def observe_task(self, result, budget, *, resources=None, chat_scope=None):
        """Observe completed task receipts only. Never block the user's task."""
        if not isinstance(result,dict) or not isinstance(budget,dict):
            return []
        task=budget.get("task_id")
        if not isinstance(task,str) or not 1<=len(task)<=128:
            return []
        if budget.get("inflight") != 0 or result.get("status") in ("AUTHORIZATION_REQUIRED","PENDING_APPROVAL"):
            return []
        if result.get("moac_diagnostic"):
            return []
        status=_tag(result.get("status"))
        calls=_int(budget.get("inference_calls_used"))
        events=[]
        uncertainty=None
        if "effect_investigation" in result:
            from cognitive_reflection import uncertain_effect_code
            uncertainty=uncertain_effect_code(result)
        if uncertainty is not None or status in FAILURES or result.get("sucesso_real") is False and result.get("code"):
            # Preserve category of failure; repeat of a *code* is not identical
            # experience. Do not merge separate tasks by code.
            events.append(self._event(task,"FAILURE",status,"FAILURE_RECEIPT",task,calls))
        elif status=="EFFECT_VERIFIED" and isinstance(result.get("motor_experience"),dict):
            # Only the existing motor executor's admission projection, not
            # an arbitrary success label or a persisted procedure's claim.
            experience=result["motor_experience"]
            n=experience.get("step_count")
            if (experience.get("status")=="COMPLETE_EFFECT_RECEIPT"
                    and experience.get("effect_verified") is True
                    and experience.get("goal_verified") is False
                    and experience.get("execution_authorized") is False
                    and experience.get("context_revalidation_required") is True
                    and type(n) is int and 1<=n<=100
                    and result.get("dispatched") is not False
                    and result.get("effect_investigation") is None):
                events.append(self._event(task,"MOTOR",status,"TASK_RECEIPT",task,calls))
        elif result.get("learning_acquired") is True and result.get("cognition_lab") and status in ("LAB_ASSUMED_IN_SCOPE","LAB_DECLARED_IN_SCOPE","LAB_ALREADY_ASSUMED","LAB_ALREADY_DECLARED"):
            # Declaration acknowledgment text is generic; dedup by task only.
            events.append(self._event(task,"DECLARATION",status,"DECLARATION_RECEIPT",task,calls))
        elif isinstance(result.get("reply"),str) and result["reply"].strip() and status in ("CONVERSATION","VISUAL_READY","SOURCES_FOUND","VEHICLE_READY"):
            event=self._event(task,"TEXT",status,"TASK_RECEIPT",result["reply"],calls)
            if status in ("CONVERSATION","SOURCES_FOUND","VEHICLE_READY") and isinstance(chat_scope,str) and 0<len(chat_scope)<=128:
                event=replace(event,digest=self._digest("TEXT","SCOPED",chat_scope+":"+event.digest,task))
            events.append(event)
        visual=result.get("visual")
        if isinstance(visual,dict) and visual.get("type") in VISUAL_TYPES and status not in FAILURES and uncertainty is None:
            # Structural output receipt, not a rendered observation.
            events.append(self._event(task,"VISUAL",status,"ARTIFACT_RECEIPT",task,calls,visual["type"],False))
        decisions=[]
        for event in events:
            decision=self.offer(event,resources=resources)
            decisions.append(decision)
            if event.kind!="TEXT" or status not in ("CONVERSATION","SOURCES_FOUND","VEHICLE_READY"):
                continue
            if decision!="CATALOGED":
                self._semantic_note(decision)
                continue
            if not isinstance(chat_scope,str) or not 0<len(chat_scope)<=128:
                self._semantic_note("CHAT_SCOPE_MISSING")
                continue
            scope="candidate:"+self._digest("TEXT","SCOPE",chat_scope,chat_scope)
            batches=()
            if status=="VEHICLE_READY":
                from moac_vehicle import plan_candidates
                candidates,report=plan_candidates(result.get("vehicle"),scope)
            elif status=="SOURCES_FOUND":
                if result.get("research_origin")!="wikipedia_extracts":
                    self._semantic_note("SOURCE_RECEIPT_MISSING")
                    continue
                from moac_semantic import public_source_batches
                batches,report=public_source_batches(result.get("sources"),scope)
                candidates=tuple(c for _,group in batches for c in group)
            else:
                if result.get("semantic_learning_blocked"):
                    self._semantic_note("UNVERIFIED_PROCEDURE_SKIPPED")
                    continue
                if calls is None or calls<=0 or budget.get("backend")!="ollama":
                    self._semantic_note("MODEL_ORIGIN_UNCONFIRMED")
                    continue
                from moac_semantic import extraction_report
                candidates,report=extraction_report(result["reply"],scope)
            self._semantic_note(report["reason"],report)
            with self._lock:
                if event.event_id in self._queue and candidates:
                    self._candidates[event.event_id]=candidates
                    self._stats["relations_extracted"]+=len(candidates)
            if status=="SOURCES_FOUND" and self._durable_public is not None:
                for source,group in batches:
                    try:
                        stored=self._durable_public("store",chat_scope,source,group)
                        with self._lock:
                            self._stats["durable_units_added"]+=int(stored or 0)
                            self._stats["durable_sources_attempted"]+=1
                    except Exception:
                        self._semantic_note("DURABLE_STORE_UNAVAILABLE")
                        with self._lock:
                            self._stats["durable_sources_failed"]+=1
        return decisions

    def recall_candidates(self, subject, chat_scope, *, include_origin=False):
        """Explicit introspection only; not a factual answer route."""
        from moac_semantic import canonical
        if not isinstance(chat_scope,str) or not 0<len(chat_scope)<=128:
            return ()
        scope="candidate:"+self._digest("TEXT","SCOPE",chat_scope,chat_scope)
        subject=canonical(subject)
        with self._lock:
            unique={}
            # Keep the newest matching public receipt and one source from
            # that receipt for ordinary composition. Distinct article
            # revisions/senses remain available as separate evidence, not
            # a merged definition. Model candidates never displace evidence.
            public=[]
            for candidates in reversed(tuple(self._candidates.values())):
                matched=[c for c in candidates if c.relation.scope==scope and
                         (c.relation.subject==subject or c.source_alias==subject)]
                if not public:
                    current=[c for c in matched if c.source=="PUBLIC_SOURCE_UNVERIFIED"]
                    if current:
                        key=(current[0].source_url,current[0].source_title)
                        public=[c for c in current if (c.source_url,c.source_title)==key]
                for candidate in matched:
                    if candidate.source!="PUBLIC_SOURCE_UNVERIFIED":
                        r=candidate.relation
                        unique.setdefault((r.fingerprint,candidate.source,candidate.source_url),candidate)
            rows=(public or list(unique.values()))[:8]
        if self._durable_public is not None and not any(c.source=="PUBLIC_SOURCE_UNVERIFIED" for c in rows):
            try:
                durable=self._durable_public("recall",chat_scope,subject,scope) or ()
                # Prefer attributable source units over model candidates in the
                # bounded result, without turning either into certified facts.
                rows=(list(durable)+rows)[:8]
            except Exception:
                self._semantic_note("DURABLE_RECALL_UNAVAILABLE")
        if include_origin:return tuple(rows)
        return tuple(c.source_span or c.render() for c in rows)

    def graph_candidates(self,chat_scope,limit=80):
        """Snapshot existing RAM candidates for one authorized conversation.
        No new extraction, promotion or retrieval side effects.
        """
        if not isinstance(chat_scope,str) or not 0<len(chat_scope)<=80:return ()
        if type(limit) is not int or not 1<=limit<=160:raise ValueError("INVALID_GRAPH_LIMIT")
        scope="candidate:"+self._digest("TEXT","SCOPE",chat_scope,chat_scope)
        out={}
        with self._lock:
            for rows in reversed(tuple(self._candidates.values())):
                for c in rows:
                    if c.relation.scope!=scope:continue
                    out.setdefault((c.relation.fingerprint,c.source,c.source_url),c)
                    if len(out)>=limit:return tuple(out.values())
        return tuple(out.values())

    def public_construction_candidates(self, chat_scope, *, limit=32):
        """Recent public evidence in the same chat, not a new corpus or bank."""
        if not isinstance(chat_scope,str) or not 0<len(chat_scope)<=128:
            return ()
        if type(limit) is not int or not 1<=limit<=32:
            raise ValueError("INVALID_CONSTRUCTION_LIMIT")
        scope="candidate:"+self._digest("TEXT","SCOPE",chat_scope,chat_scope)
        selected={}
        with self._lock:
            for rows in reversed(tuple(self._candidates.values())):
                for c in rows:
                    if c.relation.scope!=scope or c.source!="PUBLIC_SOURCE_UNVERIFIED":
                        continue
                    key=(c.relation.fingerprint,c.source_url,c.source_span)
                    selected.setdefault(key,c)
                    if len(selected)>=limit:
                        return tuple(selected.values())
        return tuple(selected.values())

    def forget_scope(self, chat_scope):
        """Drop transient relations for a deleted chat; retain only receipts."""
        if not isinstance(chat_scope,str) or not chat_scope:return
        scope="candidate:"+self._digest("TEXT","SCOPE",chat_scope,chat_scope)
        with self._lock:
            for event_id,rows in list(self._candidates.items()):
                remaining=tuple(c for c in rows if c.relation.scope!=scope)
                if remaining:self._candidates[event_id]=remaining
                else:self._candidates.pop(event_id,None)

    def offer(self, event, *, resources=None):
        if not isinstance(event,CognitiveEvent):
            raise TypeError("CognitiveEvent required")
        r=resources if isinstance(resources,dict) else {}
        now=self.clock()
        stamp=r.get("timestamp")
        fresh=type(stamp) in (int,float) and 0<=now-stamp<=10
        state=r.get("state") if fresh else "UNKNOWN"
        if state not in ("IDLE","NORMAL","FOCUSED","HIGH_LOAD","CRITICAL"):
            state="UNKNOWN"
        # Resource state does not determine truth; no new compute permission
        # is granted from missing telemetry. All work remains deferred here.
        pressure=state in ("HIGH_LOAD","CRITICAL")
        with self._lock:
            self._stats["received"]+=1
            key=(event.kind,event.digest)
            if key in self._seen:
                self._seen.move_to_end(key)
                self._stats["duplicate"]+=1
                return "DUPLICATE"
            if pressure and event.kind not in ("FAILURE","DECLARATION"):
                self._stats["resource_skipped"]+=1
                return "RESOURCE_SKIPPED"
            priority={"FAILURE":3,"DECLARATION":3,"VISUAL":2,"TEXT":1,
                      "PERCEPTION":1,"AUDIO":1,"MOTOR":2}[event.kind]
            if len(self._queue)>=self.capacity:
                victim=min(self._queue,key=lambda k:self._queue[k][0])
                if self._queue[victim][0]>priority:
                    self._stats["capacity_skipped"]+=1
                    return "CAPACITY_SKIPPED"
                del self._queue[victim]
                self._candidates.pop(victim,None)
                self._stats["evicted"]+=1
            self._seen[key]=None
            while len(self._seen)>MAX_SEEN:
                self._seen.popitem(last=False)
            self._queue[event.event_id]=(priority,event)
            self._stats["cataloged"]+=1
            return "CATALOGED"

    def snapshot(self):
        with self._lock:
            kinds=Counter(e.kind for _,e in self._queue.values())
            return {"scope":"SESSION_ONLY","durable_public_adapter":self._durable_public is not None,
                    "queued":len(self._queue),"capacity":self.capacity,
                    "by_kind":dict(kinds),"counts":{k:self._stats[k] for k in
                        ("received","cataloged","duplicate","resource_skipped","capacity_skipped","evicted","durable_units_added",
                         "durable_sources_attempted","durable_sources_failed")},
                    "inference_calls_added":0,"worker_started":False,"facts_promoted":0,
                    "semantic_learning":"CANDIDATES_ONLY","visual_learning":"NOT_INTEGRATED",
                    "candidate_relations":sum(len(v) for v in self._candidates.values()),
                    "relations_extracted":self._stats["relations_extracted"],
                    "candidate_sources":dict(Counter(c.source for group in self._candidates.values() for c in group)),
                    "semantic_diagnostic":{"last":self._last_semantic,"counts":dict(self._semantic_stats)}}
