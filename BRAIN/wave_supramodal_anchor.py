"""Derive scoped retrieval anchors from stored episode evidence, not label similarity.

No new identity, fact, observation, memory write or execution authority.
"""
from episode_reconstruction import _normalize

_MODALITIES = frozenset(('text', 'audio', 'visual', 'structural', 'motor', 'simulation'))
_LABEL_ROLES = {'subject_label': 'subject', 'object_label': 'object'}


def derive_anchors(episode, cues):
    """Require unique role IDs within the already selected episode for every label.

    Return no derived anchors on ambiguity or malformed evidence. IDs remain
    proposals, scoped to this recall; modality is stored provenance, not proof.
    """
    if episode.get('status') != 'RECALLED_PROPOSALS':
        return (), 'UNAVAILABLE'
    try:
        if episode['multimodal']['conceptual']['status'] != 'STORED_PROPOSALS':
            return (), 'CONFLICTING_PROPOSALS'
        ep_id = episode['episode_id']
        conceptual, semantic = episode['conceptual'], episode['semantic']
        if not 1 <= len(conceptual) == len(semantic) <= 31 or not 1 <= len(cues) <= 4:
            return (), 'INVALID_EVIDENCE'
        excerpts = {r['unit_id']: r for r in semantic}
        if len(excerpts) != len(semantic) or len({r['unit_id'] for r in conceptual}) != len(conceptual):
            return (), 'INVALID_EVIDENCE'
        derived = []
        for label_role, label in cues:
            if label_role not in _LABEL_ROLES:
                continue
            role = _LABEL_ROLES[label_role]
            value = _normalize(label)
            matches = set()
            for row in conceptual:
                roles = row['roles']
                if _normalize(roles.get(label_role, '')) != value:
                    continue
                excerpt = excerpts[row['unit_id']]
                key = roles[role]
                if (roles.get('episode') != ep_id or roles.get('modality') not in _MODALITIES
                        or roles.get('polarity') not in ('positive', 'negative')
                        or not isinstance(roles.get('evidence_ref'), str) or not roles['evidence_ref']
                        or not isinstance(key, str) or not 1 <= len(key) <= 256 or _normalize(key) != key
                        or row['source_id'] != excerpt['source_id']
                        or not isinstance(excerpt['text'], str) or not excerpt['text'].strip()):
                    return (), 'INVALID_EVIDENCE'
                matches.add(key)
            if len(matches) != 1:
                return (), 'AMBIGUOUS_LABEL' if matches else 'NO_LABEL_ANCHOR'
            derived.append((role, next(iter(matches))))
        return tuple(dict.fromkeys(derived)), 'DERIVED_PROPOSALS' if derived else 'NOT_APPLICABLE'
    except (KeyError, TypeError, ValueError):
        return (), 'INVALID_EVIDENCE'
