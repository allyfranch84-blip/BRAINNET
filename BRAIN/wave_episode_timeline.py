"""Bounded chronology of stored records, not a reconstruction of sensory time."""
from math import isfinite

WINDOW_SECONDS = 30
MAX_RECORDS = 16


def stored_time(value):
    return type(value) in (int, float) and isfinite(value) and 0 < value <= 253402300799


def episode_timeline(reader, node, scope):
    result = {'schema':'waves.episode_timeline.v1','status':'UNAVAILABLE',
              'clock':'STORED_WALL_CLOCK_NOT_ACQUISITION','window_seconds':WINDOW_SECONDS,
              'records':[], 'complete_history_verified':False,
              'same_experience_verified':False,'sensor_sync_verified':False,
              'causality_verified':False,'execution_authorized':False}
    try:
        stamp,step = node['timestamp'],node['step_idx']
        if node['session_id']!=scope or not stored_time(stamp) or type(step) is not int or step<0:
            return result
        rows=reader.read_episode_positions(node['node_id'],stamp)
        if len(rows)>MAX_RECORDS:
            return {**result,'status':'TRUNCATED'}
        if not rows or len({r[0] for r in rows})!=len(rows):
            return result
        anchor=[r for r in rows if r[0]==node['node_id']]
        if anchor!=[(node['node_id'],stamp,step)]:
            return {**result,'status':'ANCHOR_CHANGED'}
        groups={}
        for eid,recorded,index in rows:
            if not stored_time(recorded) or abs(recorded-stamp)>WINDOW_SECONDS or type(index) is not int or index<0:
                return result
            groups.setdefault(recorded,[]).append({'step_index':index,'selected':eid==node['node_id']})
        # Equal wall-clock timestamps do not establish a sequence within a group.
        records=[{'offset_seconds':t-stamp,'entries':sorted(entries,key=lambda r:(r['step_index'],r['selected'])),
                  'within_group_order_verified':False} for t,entries in sorted(groups.items())]
        return {**result,'status':'STORED_RECORD_NEIGHBORHOOD','records':records,
                'record_count':len(rows),'timestamp_groups':len(records)}
    except Exception:
        return result
