"""Private-scope facade; one shared guard for both memory scopes."""
import time
from perceptual_concept_bridge import recall_revalidated_kind

def recall_scene_concept(observation, *, element_id, observation_id, scope,
                         read_context, scope_allowed, check_active, recall,
                         context_authorized=False, limit=8, clock=time.monotonic):
    def allowed(s):
        return s!='semantic-public' and scope_allowed(s) is True
    def binding():
        return {'scope':scope,'observation_id':observation_id,'app':read_context()}
    return recall_revalidated_kind(observation,element_id=element_id,
        observation_id=observation_id,scope=scope,read_context=binding,
        scope_allowed=allowed,check_active=check_active,recall=recall,
        context_authorized=context_authorized,limit=limit,clock=clock)
