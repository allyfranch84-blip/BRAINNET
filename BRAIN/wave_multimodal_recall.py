"""Read-only reconstruction of already selected evidence; no imagined gaps."""
from math import isfinite
from collections import Counter
from episode_multimodal import _visual


def reconstruct_views(reader, episode, scope, *, render_outline=False, include_timeline=False, include_acquisitions=False):
    out = {'schema':'waves.reconstruction.v1','status':'UNAVAILABLE',
           'semantic':{'status':'UNAVAILABLE'},'conceptual':{'status':'UNAVAILABLE'},
           'visual':{'status':'UNAVAILABLE'},'audio':{'status':'NOT_RECONSTRUCTED'},
           'temporal':{'status':'UNAVAILABLE'},'identity_verified':False,
           'facts_verified':False,'execution_authorized':False}
    try:
        if episode['status']!='RECALLED_PROPOSALS':
            return out
        eid=episode['episode_id']; views=episode['multimodal']
        rows=views['evidence']; excerpts=episode['semantic']; concepts=episode['conceptual']
        if not 1<=len(rows)==len(excerpts)==len(concepts)<=31:
            return out
        def keys(items):
            return {(r['unit_id'],r['source_id']) for r in items}
        if len(keys(rows))!=len(rows) or keys(rows)!=keys(excerpts) or keys(rows)!=keys(concepts):
            return out
        node=reader.read_reconstruction_record(eid)
        if not node or node['node_id']!=eid or node['session_id']!=scope:
            return out
        modalities=Counter(r['modality'] for r in rows)
        out['semantic']={'status':'STORED_EXCERPTS','count':len(excerpts),'modalities':dict(modalities)}
        out['conceptual']=dict(views['conceptual'])
        out['audio']={'status':'NOT_RECONSTRUCTED','proposal_references':modalities.get('audio',0)}
        timestamp,step=node.get('timestamp'),node.get('step_idx')
        if type(timestamp) in (int,float) and isfinite(timestamp) and timestamp>0 and type(step) is int and step>=0:
            out['temporal']={'status':'STORED_EPISODE_POSITION','recorded_at_unix':timestamp,'step_index':step,
                             'sensor_acquisition_verified':False,'sequence_reconstructed':False}
        if include_timeline:
            from wave_episode_timeline import episode_timeline
            out['timeline']=episode_timeline(reader,node,scope)
        if include_acquisitions:
            from wave_av_memory import recall_acquisitions
            out['acquisitions']=recall_acquisitions(reader,scope,eid,
                expected_anchor=(node.get('context'),timestamp,step))
        if node['payload_status']=='AVAILABLE':
            visual=_visual(node)
            # No raster in chat metadata or logs. The existing GUI has no
            # confirmed consumer for this reconstructed PNG.
            out['visual']={k:v for k,v in visual.items() if k!='png_base64'}
            out['visual']['image_delivered']=False
            if render_outline and visual['status']=='RECONSTRUCTED_CONSISTENT':
                from wave_memory_outline import memory_outline
                preview=memory_outline(node['payload'])
                if preview is not None:
                    out['outline']=preview
                    out['visual']['outline_prepared']=True
        else:
            out['visual']={'status':node['payload_status'],'image_delivered':False}
        out['status']='PARTIAL_RECONSTRUCTION'
        return out
    except Exception:
        return out
