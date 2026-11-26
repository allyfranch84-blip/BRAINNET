"""Classify a UI knowledge graph into application categories.

Combines UIA/DOM structure with optional OCR/VISION tokens.
Scores are match weights, not calibrated probabilities.
"""
from __future__ import annotations

from ui_knowledge_graph import UIKnowledgeGraph
from ui_ontology import UIKind
from ui_site_profile import UISiteProfile, load_profiles


def _ocr_blob(graph: UIKnowledgeGraph, extra_tokens) -> str:
    parts = [str(t).casefold() for t in extra_tokens or ()]
    for node in graph.flatten():
        if 'OCR' in node.sources or 'VISION' in node.sources:
            parts.append(node.role)
    return ' '.join(parts)


def _process_name(graph: UIKnowledgeGraph) -> str:
    return str(graph.app.get('process_name') or '').casefold()


def _has_kind(graph: UIKnowledgeGraph, kind: str) -> bool:
    return any(node.kind.value == kind for node in graph.flatten() if node is not graph.root)


def score_profile(graph: UIKnowledgeGraph, profile: UISiteProfile, *, ocr_tokens=()) -> dict:
    blob = _ocr_blob(graph, ocr_tokens)
    process = _process_name(graph)
    matched, missing_required = [], []
    score = 0.0
    for expected in profile.expected_elements:
        present = _has_kind(graph, expected.kind)
        if present:
            score += 2.0 if expected.required else 1.0
            matched.append({'kind': expected.kind, 'role': expected.role})
        elif expected.required:
            score -= 2.0
            missing_required.append(expected.kind)
    token_hits = [tok for tok in profile.ocr_tokens if tok in blob]
    score += 0.5 * len(token_hits)
    if any(hint in process for hint in profile.process_hints):
        score += 0.5
    instance = None
    for name in profile.instances:
        if name.casefold() in blob or name.casefold() in process:
            instance = name
            score += 1.0
            break
    required = sum(1 for e in profile.expected_elements if e.required)
    required_hit = required - len(missing_required)
    structural_ok = required == 0 or required_hit == required
    structural_max = sum(2.0 if e.required else 1.0 for e in profile.expected_elements) or 1.0
    structural_got = sum((2.0 if e.required else 1.0) for e in profile.expected_elements if _has_kind(graph, e.kind))
    support = round(max(0.0, min(1.0, structural_got / structural_max)), 3)
    return {
        'profile_id': profile.id,
        'category': profile.category,
        'instance': instance,
        'match_score': round(score, 3),
        'support': support,
        'matched_elements': matched,
        'missing_required': missing_required,
        'token_hits': token_hits,
        'structural_ok': structural_ok,
        'workflow': list(profile.workflow),
        'possible_actions': list(profile.possible_actions),
        'probability': None,
        'action_authorized': False,
    }


def classify_graph(graph: UIKnowledgeGraph, *, profiles=None, ocr_tokens=()) -> dict:
    catalog = list(profiles) if profiles is not None else load_profiles()
    if not catalog:
        return {'status': 'INCONCLUSIVE', 'reason': 'no_profiles', 'action_authorized': False}
    ranked = [score_profile(graph, profile, ocr_tokens=ocr_tokens) for profile in catalog]
    ranked.sort(key=lambda row: row['match_score'], reverse=True)
    best, second = ranked[0], ranked[1] if len(ranked) > 1 else None
    kinds = graph.kinds()
    important = [{'kind': node.kind.value, 'role': node.role, 'sources': list(node.sources),
                  'possible_actions': list(node.possible_actions),
                  'affordances': list(node.affordances),
                  'object_state': dict(node.object_state),
                  'action_authorized': False}
                 for node in graph.flatten()
                 if node is not graph.root and node.kind in (
                     UIKind.TEXTBOX, UIKind.BUTTON, UIKind.DOCUMENT, UIKind.LIST, UIKind.TREE,
                     UIKind.TIMELINE, UIKind.IMAGE, UIKind.TAB, UIKind.MENU, UIKind.VIDEOPLAYER,
                     UIKind.CHAT)]
    if not best['structural_ok'] or best['match_score'] < 1.5:
        return {
            'status': 'INCONCLUSIVE',
            'reason': 'no_structural_category_match',
            'ranked': ranked[:3],
            'important_elements': important,
            'kinds': kinds,
            'category': None,
            'instance': None,
            'generalized': False,
            'support': best.get('support'),
            'action_authorized': False,
        }
    margin = best['match_score'] - (second['match_score'] if second else 0)
    generalized = best['instance'] is None
    evidence = 'HYPOTHESIS' if (not any('UIA' in n.sources or 'DOM' in n.sources for n in graph.flatten())
                                or margin < 0.5) else 'OBSERVED'
    return {
        'status': 'OBSERVED',
        'evidence_status': evidence,
        'category': best['category'],
        'instance': best['instance'] or 'UNKNOWN',
        'generalized': generalized,
        'match_score': best['match_score'],
        'support': best.get('support'),
        'probability': None,
        'workflow': best['workflow'],
        'possible_actions': best['possible_actions'],
        'important_elements': important,
        'kinds': kinds,
        'ranked': ranked[:3],
        'action_authorized': False,
    }
