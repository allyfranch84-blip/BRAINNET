"""HN05a: supervised scalar-frequency calibration using existing WAVES ranking.
No new field implementation, neural oscillator, coupling, persistence or live hook.
All episodes are explicit, scoped, offline replays of caller-supplied embeddings.
"""
import math
import time
import numpy as np
from wave_scope import ScopedWaveField, indexed_task, wave_origin, task_scope, PRODUCERS
from active_wave_field import OPERATIONS

FREQUENCIES = (0., .125, .25, .5, 1., 2., 4.)
ARMS = ("query_only", "static", "decay", "phase")


def _seconds(x):
    if type(x) not in (int,float) or not math.isfinite(x) or not 0 <= x <= 60:
        raise ValueError("INVALID_REPLAY_TIMESTAMP")
    return float(x)


def _prepare(splits, projection):
    ids, groups, prepared = set(), {}, {}
    for split, rows in splits.items():
        if not isinstance(rows,(list,tuple)) or not 1 <= len(rows) <= 16:
            raise ValueError("INVALID_SPLIT_SIZE")
        prepared[split] = []
        for row in rows:
            if not isinstance(row,dict) or set(row)!={"id","source_group","events","query","candidates","expected_index","query_at"}:
                raise ValueError("INVALID_EPISODE")
            i,g = row["id"],row["source_group"]
            if any(not isinstance(v,str) or not 1 <= len(v) <= 128 or not v.strip() for v in (i,g)) or i in ids:
                raise ValueError("INVALID_EPISODE_ID")
            if g in groups and groups[g] != split:
                raise ValueError("SOURCE_GROUP_LEAKAGE")
            ids.add(i); groups[g]=split
            events,candidates = row["events"],row["candidates"]
            if not isinstance(events,(list,tuple)) or not 1 <= len(events) <= 8:
                raise ValueError("INVALID_EVENT_COUNT")
            if not isinstance(candidates,(list,tuple)) or not 2 <= len(candidates) <= 16:
                raise ValueError("INVALID_CANDIDATE_COUNT")
            expected=row["expected_index"]
            if type(expected) is not int or not 0 <= expected < len(candidates):
                raise ValueError("INVALID_ORACLE")
            qtime=_seconds(row["query_at"])
            last=-1.
            encoded=[]
            for e in events:
                if not isinstance(e,dict) or set(e)!={"at","producer","operation","embedding"}:
                    raise ValueError("INVALID_EVENT")
                t=_seconds(e["at"])
                if t < last or t > qtime or e["producer"] not in PRODUCERS or e["operation"] not in OPERATIONS:
                    raise ValueError("INVALID_EVENT_ORDER_OR_SCOPE")
                last=t
                encoded.append((t,e["producer"],e["operation"],projection.encode(e["embedding"])))
            prepared[split].append((encoded,qtime,projection.encode(row["query"]),
                                    [projection.encode(v) for v in candidates],expected))
    return prepared


def _replay(episode, frequencies):
    events,query_at,query,candidates,expected=episode
    if task_scope.get() is not None:
        raise ValueError("LAB_REPLAY_REQUIRES_NO_LIVE_TASK")
    now=[0.]
    field=ScopedWaveField(clock=lambda:now[0])
    with indexed_task("hn05-lab"):
        for at,producer,operation,vector in events:
            now[0]=at
            with wave_origin(producer):
                if not field.observe(operation,vector):
                    raise ValueError("REPLAY_EVENT_REJECTED")
        now[0]=query_at
        results={}
        for f in frequencies:
            r=field.compare_temporal(task_id="hn05-lab",query=query,candidates=candidates,frequency_hz=f)
            if r["status"]!="EXPERIMENTAL":
                raise ValueError("REPLAY_"+r["status"])
            results[f]={arm:r["arms"][arm]["top_index"] for arm in ARMS}
    return results,expected


def _score(rows, frequency, arm):
    return [pred[frequency][arm]==expected for pred,expected in rows]


def _metrics(rows,frequency):
    return {arm:{"correct":sum(_score(rows,frequency,arm)),
                 "abstained":sum(pred[frequency][arm] is None for pred,_ in rows)}
            for arm in ARMS}


def calibrate_frequency(projection, *, train, validation, test):
    """Fit on training accuracy, freeze selection with validation, test only reports.
    Frequency zero is the existing decay arm. Ties favor the simpler frequency.
    Source group separation is declarative; not proof of corpus independence.
    """
    started=time.perf_counter()
    cases=_prepare(dict(train=train,validation=validation,test=test),projection)
    prep_s=time.perf_counter()-started
    started=time.perf_counter()
    fitted=[_replay(e,FREQUENCIES) for e in cases["train"]]
    train_scores=[{"frequency_hz":f,"correct":sum(_score(fitted,f,"phase"))} for f in FREQUENCIES]
    best=max(train_scores,key=lambda r:(r["correct"],-r["frequency_hz"]))["frequency_hz"]
    train_s=time.perf_counter()-started
    started=time.perf_counter()
    choices=tuple(sorted({0.,best}))
    checked=[_replay(e,choices) for e in cases["validation"]]
    new=_score(checked,best,"phase")
    lost={arm:sum(a and not b for a,b in zip(_score(checked,0.,arm),new))
          for arm in ("query_only","static","decay")}
    gain=sum(new)-sum(_score(checked,0.,"decay"))
    eligible=best!=0. and gain>0 and not any(lost.values())
    selected=best if eligible else 0.
    validation_s=time.perf_counter()-started
    # No tuning, no candidate promotion based on this partition.
    started=time.perf_counter()
    final=[_replay(e,choices) for e in cases["test"]]
    final_s=time.perf_counter()-started
    return {"schema":"brainnet.hn05a.lab.v1","frequency_grid_hz":list(FREQUENCIES),
            "trained_frequency_hz":best,"selected_frequency_hz":selected,
            "frequency_fitted":best!=0.,"candidate_eligible_in_lab":eligible,
            "train_scores":train_scores,"train_total":len(fitted),
            "validation_total":len(checked),"validation_candidate":_metrics(checked,best),
            "validation_lost_correct":lost,"validation_gain_over_decay":gain,
            "test_total":len(final),"test_candidate":_metrics(final,best),
            "test_selected":_metrics(final,selected),
            "seconds":{"preparation":prep_s,"train":train_s,"validation":validation_s,"test":final_s},
            "projection":projection.metadata(),"coupling_learned":False,
            "neural_weights_trained":False,"production_promoted":False,
            "persistent_memory_written":False,"action_authorized":False}
