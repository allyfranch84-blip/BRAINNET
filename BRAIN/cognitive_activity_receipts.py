"""Read-only GUI evidence from actual MOAC boundaries. Never grants authority."""
import time

SOURCE = "BrainnetBridge._vehicle_chat"
STATES = {
    "expression_plan_started": "PLAN_STARTED",
    "expression_plan_built": "PLAN_BUILT",
    "expression_plan_failed": "PLAN_FAILED",
    "source_study_started": "STUDY_STARTED",
    "study_proposals_stored": "PROPOSALS_STORED",
}

def publish(push_event, task_id, kind, receipt=None):
    # Telemetry failure must not change the result of the observed operation.
    try:
        if not isinstance(task_id, str) or not task_id or kind not in STATES:
            return False
        event = {"task_id": task_id, "source": SOURCE, "timestamp": time.time(),
                 "kind": kind, "state": STATES[kind], "evidence_version": 1}
        if kind == "study_proposals_stored":
            if not isinstance(receipt, dict) or receipt.get("status") != "PROPOSED" or receipt.get("facts_verified") is not False:
                return False
            added = receipt.get("added")
            if type(added) is not int or not 0 < added <= 1000000:
                return False
            event.update(units_added=added, facts_verified=False)
        push_event("aios:reasoning", event)
        return True
    except Exception:
        return False
