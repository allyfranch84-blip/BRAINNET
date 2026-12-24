"""Semantic tree plus graph of UI objects built from an ephemeral scene graph.

Perception only. Serializing a graph does not authorize execution.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ui_ontology import (
    Affordance, RelationType, UIKind, catalog_affordances, kind_from_role,
)
from ui_scene_graph import SceneElement, UISceneGraph, overlap


def _contains(outer, inner) -> bool:
    if not outer or not inner:
        return False
    return (outer[0] <= inner[0] and outer[1] <= inner[1]
            and outer[2] >= inner[2] and outer[3] >= inner[3]
            and overlap(outer, inner) > 0)


def _area(bbox) -> float:
    if not bbox:
        return 0.0
    return max(0.0, (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))


def _adjacent_right(left, right, max_gap=80) -> bool:
    if not left or not right:
        return False
    gap = right[0] - left[2]
    if gap < -4 or gap > max_gap:
        return False
    y_overlap = min(left[3], right[3]) - max(left[1], right[1])
    height = min(left[3] - left[1], right[3] - right[1])
    return height > 0 and y_overlap / height >= 0.3


def _nearby_below(upper, lower, max_gap=80) -> bool:
    if not upper or not lower:
        return False
    gap = lower[1] - upper[3]
    if gap < -12 or gap > max_gap:
        return False
    x_overlap = min(upper[2], lower[2]) - max(upper[0], lower[0])
    width = min(upper[2] - upper[0], lower[2] - lower[0])
    return width > 0 and x_overlap / width >= 0.3


@dataclass(frozen=True)
class UIRelation:
    source_id: str
    type: str
    target_id: str
    basis: str

    def to_dict(self):
        return {'source_id': self.source_id, 'type': self.type, 'target_id': self.target_id, 'basis': self.basis}


@dataclass
class UINode:
    node_id: str
    kind: UIKind
    role: str
    bbox: tuple | None
    sources: tuple
    possible_actions: tuple
    children: list = field(default_factory=list)
    uncertainty: tuple = ()
    name_present: bool = False
    affordances: tuple = ()
    object_state: dict = field(default_factory=dict)
    relations: list = field(default_factory=list)

    def to_dict(self, *, include_names=False):
        data = {
            'node_id': self.node_id,
            'kind': self.kind.value,
            'role': self.role,
            'bbox': list(self.bbox) if self.bbox else None,
            'sources': list(self.sources),
            'possible_actions': list(self.possible_actions),
            'affordances': list(self.affordances),
            'object_state': dict(self.object_state),
            'relations': [rel.to_dict() if isinstance(rel, UIRelation) else rel for rel in self.relations],
            'uncertainty': list(self.uncertainty),
            'name_present': self.name_present,
            'action_authorized': False,
            'children': [child.to_dict(include_names=include_names) for child in self.children],
        }
        if include_names:
            data['include_names'] = True
        return data


@dataclass
class UIKnowledgeGraph:
    observation_id: str
    app: dict
    root: UINode
    warnings: list = field(default_factory=list)
    relations: list = field(default_factory=list)

    def to_dict(self, *, include_names=False):
        return {
            'observation_id': self.observation_id,
            'app': {
                'hwnd': self.app.get('hwnd'),
                'pid': self.app.get('pid'),
                'process_name': self.app.get('process_name'),
            },
            'root': self.root.to_dict(include_names=include_names),
            'relations': [rel.to_dict() for rel in self.relations],
            'warnings': list(self.warnings),
            'action_authorized': False,
        }

    def flatten(self) -> list[UINode]:
        out = []

        def walk(node):
            out.append(node)
            for child in node.children:
                walk(child)

        walk(self.root)
        return out

    def kinds(self) -> dict[str, int]:
        counts = {}
        for node in self.flatten():
            counts[node.kind.value] = counts.get(node.kind.value, 0) + 1
        return counts


def _merged_state(element: SceneElement) -> dict:
    enabled = offscreen = readonly = focused = pressed = None
    value = None
    for evidence in element.evidence:
        state = evidence.state or {}
        if state.get('enabled') is not None:
            enabled = bool(state.get('enabled'))
        if state.get('offscreen') is not None:
            offscreen = bool(state.get('offscreen'))
        if state.get('readonly') is not None:
            readonly = bool(state.get('readonly'))
        if state.get('focused') is not None:
            focused = bool(state.get('focused'))
        if state.get('pressed') is not None:
            pressed = bool(state.get('pressed'))
        if 'value' in state:
            value = state.get('value')
    empty = None if value is None else (str(value).strip() == '')
    loading = None
    return {
        'enabled': enabled,
        'disabled': (not enabled) if enabled is not None else None,
        'focused': focused,
        'empty': empty,
        'readonly': readonly,
        'loading': loading,
        'pressed': pressed,
        'offscreen': offscreen,
    }


def _affordances_for(kind: UIKind, object_state: dict, possible_actions: tuple) -> tuple:
    catalog = [item.value for item in catalog_affordances(kind)]
    if 'CLICK' in possible_actions and Affordance.CLICK.value not in catalog:
        catalog.append(Affordance.CLICK.value)
    if 'EXPAND' in possible_actions and Affordance.EXPAND.value not in catalog:
        catalog.append(Affordance.EXPAND.value)
    if object_state.get('enabled') is False or object_state.get('readonly') is True:
        return tuple(catalog)
    return tuple(catalog)


def _from_element(element: SceneElement) -> UINode:
    sources = tuple(sorted({e.source for e in element.evidence}))
    kind = kind_from_role(element.role)
    object_state = _merged_state(element)
    actions = tuple(element.possible_interactions)
    return UINode(
        node_id=element.element_id,
        kind=kind,
        role=element.role,
        bbox=element.bbox,
        sources=sources,
        possible_actions=actions,
        uncertainty=tuple(element.uncertainty),
        name_present=bool(element.name),
        affordances=_affordances_for(kind, object_state, actions),
        object_state=object_state,
    )


def _add_relation(graph: UIKnowledgeGraph, source: UINode, rel_type: RelationType, target: UINode, basis: str):
    edge = UIRelation(source.node_id, rel_type.value, target.node_id, basis)
    graph.relations.append(edge)
    source.relations.append(edge)


def _promote_players(nodes: list[UINode]):
    timelines = [n for n in nodes if n.kind == UIKind.TIMELINE]
    for node in nodes:
        if node.kind != UIKind.IMAGE:
            continue
        if any(_nearby_below(node.bbox, timeline.bbox) or overlap(node.bbox, timeline.bbox) >= 0.15
               for timeline in timelines):
            node.kind = UIKind.VIDEOPLAYER
            node.affordances = _affordances_for(node.kind, node.object_state, node.possible_actions)


def _spatial_relations(graph: UIKnowledgeGraph, nodes: list[UINode]):
    textboxes = [n for n in nodes if n.kind == UIKind.TEXTBOX]
    buttons = [n for n in nodes if n.kind == UIKind.BUTTON]
    for box in textboxes:
        candidates = [b for b in buttons if _adjacent_right(box.bbox, b.bbox)]
        if len(candidates) == 1:
            _add_relation(graph, box, RelationType.CONNECTED_TO, candidates[0], 'spatial_adjacent_right')
    for player in (n for n in nodes if n.kind == UIKind.VIDEOPLAYER):
        timelines = [t for t in nodes if t.kind == UIKind.TIMELINE
                     and (_nearby_below(player.bbox, t.bbox) or overlap(player.bbox, t.bbox) >= 0.15)]
        if len(timelines) == 1:
            _add_relation(graph, player, RelationType.HAS, timelines[0], 'spatial_player_timeline')


def annotate_category_relations(graph: UIKnowledgeGraph, category: str | None):
    if not category:
        return
    nodes = [n for n in graph.flatten() if n is not graph.root]
    if category == 'Chat IA':
        documents = [n for n in nodes if n.kind in (UIKind.DOCUMENT, UIKind.LIST, UIKind.CHAT)]
        for node in documents:
            _add_relation(graph, node, RelationType.BELONGS_TO, graph.root, 'category_conversation')
    elif category == 'IDE':
        trees = [n for n in nodes if n.kind == UIKind.TREE]
        editors = [n for n in nodes if n.kind == UIKind.DOCUMENT]
        if len(trees) == 1 and len(editors) == 1:
            _add_relation(graph, trees[0], RelationType.CONNECTED_TO, editors[0], 'category_explorer_editor')


def build_knowledge_graph(scene: UISceneGraph) -> UIKnowledgeGraph:
    frame = scene.frame or {}
    window_bbox = frame.get('window_rect')
    if isinstance(window_bbox, (list, tuple)) and len(window_bbox) == 4:
        window_bbox = tuple(window_bbox)
    else:
        window_bbox = None
    root = UINode(
        node_id=f'{scene.observation_id}:window',
        kind=UIKind.WINDOW,
        role='window',
        bbox=window_bbox,
        sources=('UIA',) if scene.elements else (),
        possible_actions=(),
        object_state={'enabled': True, 'disabled': False, 'focused': None, 'empty': None,
                      'readonly': None, 'loading': None, 'pressed': None, 'offscreen': False},
    )
    nodes = [_from_element(element) for element in scene.elements]
    registered={e.element_id for e in scene.elements if any(
        v.coordinate_space=='screen_physical' and v.state.get('offscreen') is not True
        for v in e.evidence)}
    active=[n for n in nodes if n.node_id in registered]
    _promote_players(active)
    nodes.sort(key=lambda node: _area(node.bbox), reverse=True)
    graph = UIKnowledgeGraph(scene.observation_id, dict(scene.app), root, list(scene.warnings), [])
    containers=[n for n in active if n.bbox and n.kind in {
        UIKind.PANEL,UIKind.WINDOW,UIKind.TOOLBAR,UIKind.DIALOG,UIKind.MENU,
        UIKind.LIST,UIKind.TREE,UIKind.DOCUMENT,UIKind.TAB,UIKind.VIDEOPLAYER}]
    siblings={}
    for node in nodes:
        parent=root
        if node.node_id in registered and node.bbox:
            candidates=[c for c in containers if _area(c.bbox)>_area(node.bbox)
                        and _contains(c.bbox,node.bbox)]
            if candidates:
                smallest=min(_area(c.bbox) for c in candidates)
                owners=[c for c in candidates if _area(c.bbox)==smallest]
                if len(owners)==1:parent=owners[0]
                else:graph.warnings.append('ambiguous_container')
            siblings.setdefault(parent.node_id,[]).append(node)
            _add_relation(graph,node,RelationType.CONTAINED_IN,parent,'bbox_containment')
        parent.children.append(node)
    for group in siblings.values():_spatial_relations(graph,group)
    if any(n.uncertainty for n in nodes):
        graph.warnings.append('hypothesis_nodes_present')
    return graph
