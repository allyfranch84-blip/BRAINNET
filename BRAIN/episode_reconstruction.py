"""R04: bounded reconstruction from existing scoped H-MEM proposals.

Reuses the exact-anchor and ambiguity-abstention approach of MEM-003.
No capture, writes, imagined gap filling or authorization. Caller owns scope.
"""


def _normalize(value):
    from moac_conceptual_memory import normalized
    return normalized(value)


def _result(status, **fields):
    return {"status": status, "identity_verified": False,
            "facts_verified": False, "execution_authorized": False, **fields}


def _read(memory, scope, role, value, limit):
    receipt = memory.recall_episode_concepts(scope, value, role=role, limit=limit)
    if (receipt["scope"] != scope or receipt["role"] != role
            or receipt["value"] != _normalize(value)):
        raise ValueError("RECALL_CONTEXT_MISMATCH")
    if receipt["status"] == "TRUNCATED" or receipt["truncated"]:
        return None
    rows = receipt["candidates"]
    if (receipt["status"] != ("CANDIDATES" if rows else "NO_MATCH")
            or len(rows) > limit):
        raise ValueError("INVALID_RECALL_RECEIPT")
    for row in rows:
        roles = row["roles"]
        if (row["scope"] != scope or row["reference"] != "episode:" + roles["episode"]
                or _normalize(roles[role]) != _normalize(value)
                or row["kind"] != "relation" or not row["evidence"]):
            raise ValueError("EVIDENCE_MISMATCH")
    return rows


def recover_episode(memory, scope, cues, *, limit=16, include_views=False, render_visual=False):
    """Intersect episode IDs from up to four exact role/value cues.

    Cues apply at episode level, not necessarily to the same relation.
    Recover only stored excerpts and proposals; unknown views remain unknown.
    No claim of an atomic snapshot under concurrent writers.
    """
    if not isinstance(cues, (tuple, list)) or not 1 <= len(cues) <= 4:
        raise ValueError("INVALID_CUES")
    if type(limit) is not int or not 1 <= limit <= 31:
        raise ValueError("INVALID_LIMIT")
    allowed = {"subject", "object", "subject_label", "object_label"}
    checked = []
    for cue in cues:
        if not isinstance(cue, (list, tuple)) or len(cue) != 2:
            raise ValueError("INVALID_CUE")
        role, value = cue
        if (not isinstance(role, str) or role not in allowed
                or not isinstance(value, str) or not value.strip() or len(value) > 256):
            raise ValueError("INVALID_CUE")
        checked.append((role, value))
    matches = None
    for role, value in checked:
        rows = _read(memory, scope, role, value, limit)
        if rows is None:
            return _result("SEARCH_INCOMPLETE")
        ids = {row["roles"]["episode"] for row in rows}
        matches = ids if matches is None else matches & ids
    if not matches:
        return _result("NO_MATCH")
    if len(matches) != 1:
        return _result("AMBIGUOUS", episode_ids=sorted(matches))
    episode_id = next(iter(matches))
    rows = _read(memory, scope, "episode", episode_id, limit)
    if rows is None:
        return _result("SEARCH_INCOMPLETE")
    if not rows or any(row["roles"]["episode"] != episode_id for row in rows):
        raise ValueError("EPISODE_EVIDENCE_MISMATCH")
    if not all(any(_normalize(row["roles"].get(role, "")) == _normalize(value)
                   for row in rows) for role, value in checked):
        raise ValueError("CUE_EVIDENCE_CHANGED")
    node = memory.get_episodic_node(episode_id)
    if not node or node["session_id"] != scope or node["node_id"] != episode_id:
        raise ValueError("EPISODE_UNAVAILABLE")
    result = _result("RECALLED_PROPOSALS", episode_id=episode_id,
                   semantic=[{"text": row["evidence"], "unit_id": row["unit_id"],
                              "source_id": row["source_id"]} for row in rows],
                   conceptual=[{"roles": dict(row["roles"]), "unit_id": row["unit_id"],
                                "source_id": row["source_id"]} for row in rows],
                   visual={"status": "CODEC_REFERENCE_ONLY" if node["context"] == "moac-contours-1"
                           else "UNAVAILABLE"}, audio={"status": "NOT_RECONSTRUCTED"})
    if include_views or render_visual:
        from episode_multimodal import assemble_views
        views = assemble_views(node, rows, scope=scope, episode_id=episode_id, render_visual=render_visual)
        result['visual'] = views.pop('visual')
        result['audio'] = views.pop('audio')
        result['multimodal'] = views
    return result
