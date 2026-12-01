"""Incremental interface learning: provisional category profiles, not a second brain.

Writes only to a caller-supplied directory. Never authorizes action.
Match support is a normalized weight, not a calibrated probability.
"""
from __future__ import annotations

from pathlib import Path
import json
import re
import time


def _slug(value: str) -> str:
    text = re.sub(r'[^a-z0-9]+', '_', str(value).casefold()).strip('_')
    if not text or len(text) > 64:
        raise ValueError('invalid profile key')
    return text


def _kinds_from_world(world: dict) -> list[dict]:
    seen = []
    for item in world.get('important_elements') or []:
        kind = item.get('kind')
        if kind and kind not in {row['kind'] for row in seen}:
            seen.append({'kind': kind, 'role': item.get('role') or kind.casefold(),
                         'required': kind in ('Textbox', 'Button', 'Document', 'Tree', 'List')})
    return seen


def _fingerprint(world: dict) -> str:
    kinds = sorted((world.get('kinds') or {}).keys())
    return _slug((world.get('category') or 'unknown') + '_' + '_'.join(kinds[:6] or ['empty']))


def load_learned(directory: Path) -> list[dict]:
    folder = Path(directory)
    if not folder.is_dir():
        return []
    rows = []
    for path in sorted(folder.glob('provisional_*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            data['_path'] = str(path)
            rows.append(data)
    return rows


def learn_from_world(world: dict, directory: Path, *, min_support=0.5) -> dict:
    """Create or refine a provisional profile when the instance is unknown.

    Known instances are skipped. Does not write Kernel DBs.
    """
    if world.get('status') != 'OBSERVED' or not world.get('category'):
        return {'status': 'SKIPPED', 'reason': 'no_category', 'action_authorized': False}
    support = world.get('support')
    if support is not None and support < min_support:
        return {'status': 'SKIPPED', 'reason': 'low_support', 'support': support, 'action_authorized': False}
    if world.get('instance') not in (None, 'UNKNOWN') and not world.get('generalized'):
        return {'status': 'KNOWN', 'instance': world.get('instance'), 'category': world.get('category'),
                'action_authorized': False}
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    key = _fingerprint(world)
    path = folder / f'provisional_{key}.json'
    now = time.time()
    elements = _kinds_from_world(world)
    if path.is_file():
        prior = json.loads(path.read_text(encoding='utf-8'))
        observations = int(prior.get('observations') or 1) + 1
        merged = {item['kind']: item for item in (prior.get('expected_elements') or [])}
        for item in elements:
            merged.setdefault(item['kind'], item)
        payload = {
            **prior,
            'status': 'PROVISIONAL',
            'expected_elements': list(merged.values()),
            'observations': observations,
            'last_match_score': world.get('match_score'),
            'last_support': support,
            'updated_at': now,
            'action_authorized': False,
        }
        payload.pop('_path', None)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        return {'status': 'REFINED', 'path': str(path), 'observations': observations,
                'category': world.get('category'), 'action_authorized': False}
    payload = {
        'id': f'provisional_{key}',
        'status': 'PROVISIONAL',
        'category': world['category'],
        'instances': [],
        'expected_elements': elements,
        'workflow': list(world.get('workflow') or []),
        'possible_actions': list(world.get('possible_actions') or []),
        'observations': 1,
        'match_score': world.get('match_score'),
        'support': support,
        'probability': None,
        'created_at': now,
        'action_authorized': False,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': 'CREATED', 'path': str(path), 'category': world.get('category'),
            'observations': 1, 'action_authorized': False}


def propose_communication(scene, *, lesson=None):
    """Read-only hypothesis from registered geometry and canonical UI kinds.

    A neighboring button is not necessarily a submit button. This experimental
    transfer contract does not dispatch, authorize, or persist any action.
    """
    from ui_ontology import UIKind, kind_from_role
    from ui_knowledge_graph import _adjacent_right, _nearby_below

    def result(status, **extra):
        return {'status': status, 'observation_id': scene.observation_id,
                'action_authorized': False, 'requires_revalidation': True, **extra}

    if lesson is not None and lesson != {
            'schema': 1, 'scope': 'SIMULATED_ONLY', 'goal': 'communicate_text',
            'roles': ['Textbox', 'Button'], 'relation': 'adjacent',
            'steps': ['prepare_text', 'submit', 'verify_new_message'],
            'execution_authorized': False}:
        return result('INVALID_LESSON')
    if scene.frame.get('coordinate_space') != 'screen_physical' or not scene.frame.get('registration_id'):
        return result('INCONCLUSIVE')
    window = scene.frame.get('window_rect')
    if not isinstance(window, (list, tuple)) or len(window) != 4:
        return result('INCONCLUSIVE')

    def eligible(element):
        if not element.bbox or not element.evidence:
            return False
        if element.evidence[0].coordinate_space != 'screen_physical':
            return False
        if any(e.state.get('enabled') is False or e.state.get('offscreen') is True
               for e in element.evidence):
            return False
        a,b,c,d = element.bbox
        return window[0] <= a < c <= window[2] and window[1] <= b < d <= window[3]

    inputs = [e for e in scene.elements if kind_from_role(e.role) == UIKind.TEXTBOX
              and eligible(e) and not any(ev.state.get('readonly') is True for ev in e.evidence)]
    buttons = [e for e in scene.elements if kind_from_role(e.role) == UIKind.BUTTON and eligible(e)]
    pairs = [(field, button) for field in inputs for button in buttons
             if _adjacent_right(field.bbox, button.bbox) or _nearby_below(field.bbox, button.bbox)]
    if len(pairs) != 1:
        return result('AMBIGUOUS' if len(pairs)>1 else 'INCONCLUSIVE')
    field, button = pairs[0]
    return result('CANDIDATE', mode='TRANSFER' if lesson is not None else 'EXPLORATION',
                  input_id=field.element_id, submit_id=button.element_id,
                  input_bbox=field.bbox, submit_bbox=button.bbox,
                  concept_verified=False)


def verify_simulated_communication(scene, proposal, *, expected_text, destination,
                                   before, prepared, after, dispatch_receipt):
    """Produce the existing Experience contract from independent fixture snapshots.

    Simulated-only: never accepts physical receipts or grants runtime authority.
    A changed screen or cleared input alone is not a communication goal.
    """
    from ui_scene_graph import Experience
    exp = Experience(scene.observation_id, 'communicate_text')
    snapshots = (before, prepared, after)
    if (proposal.get('status') != 'CANDIDATE'
            or proposal.get('observation_id') != scene.observation_id
            or not isinstance(expected_text, str) or not expected_text
            or not isinstance(destination, str) or not destination
            or any(not isinstance(s, dict) or s.get('scope') != 'SIMULATED_ONLY'
                   or s.get('destination') != destination for s in snapshots)
            or dispatch_receipt.get('scope') != 'SIMULATED_ONLY'
            or dispatch_receipt.get('observation_id') != scene.observation_id
            or dispatch_receipt.get('input_id') != proposal.get('input_id')
            or dispatch_receipt.get('submit_id') != proposal.get('submit_id')):
        exp.rejected_reason = 'context_or_receipt_mismatch'
        return exp
    executed = (dispatch_receipt.get('authorized') is True
                and dispatch_receipt.get('typed') is True
                and dispatch_receipt.get('submitted') is True)
    exp.authorized_action = {'authorized': dispatch_receipt.get('authorized') is True,
                             'executed': executed, 'scope': 'SIMULATED_ONLY'}
    try:
        old, middle, new = (s['messages'] for s in snapshots)
        if not all(isinstance(rows, list) for rows in (old,middle,new)):
            raise ValueError('invalid messages')
        ids = [row['id'] for row in old]
        fresh = new[len(old):]
        effect = (executed and before.get('draft') == ''
                  and prepared.get('draft') == expected_text
                  and middle == old and after.get('draft') == '')
        goal = (effect and new[:len(old)] == old and len(fresh) == 1
                and isinstance(fresh[0]['id'], str) and bool(fresh[0]['id'])
                and fresh[0]['id'] not in ids
                and fresh[0]['text'] == expected_text
                and fresh[0]['destination'] == destination)
    except (KeyError, TypeError, ValueError, IndexError):
        exp.rejected_reason = 'invalid_observation'
        return exp
    exp.effect = {'observed': effect, 'scope': 'SIMULATED_ONLY'}
    exp.goal_check = {'verified': goal, 'scope': 'SIMULATED_ONLY'}
    if not goal:
        exp.rejected_reason = 'goal_not_verified'
    return exp


def consolidate_simulated_communication(experience):
    """Extract a coordinate-free experimental lesson, not an executable skill."""
    candidate = experience.candidate()
    if (experience.hypothesis != 'communicate_text' or not candidate['learning_candidate']
            or any((candidate.get(key) or {}).get('scope') != 'SIMULATED_ONLY'
                   for key in ('authorized_action', 'effect', 'goal_check'))):
        return None
    return {'schema': 1, 'scope': 'SIMULATED_ONLY', 'goal': 'communicate_text',
            'roles': ['Textbox', 'Button'], 'relation': 'adjacent',
            'steps': ['prepare_text', 'submit', 'verify_new_message'],
            'execution_authorized': False}
