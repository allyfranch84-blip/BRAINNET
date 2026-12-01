"""Transfer in two virtual layouts. No OS access or generated model calls."""
from copy import deepcopy

import pytest

from ui_interface_learning import (propose_communication,
    verify_simulated_communication, consolidate_simulated_communication)
from ui_scene_graph import build_scene_graph


def make_scene(layout, *, distractor=False):
    field, button = ((20,100,200,145),(210,105,250,140)) if layout == 'A' else (
        (100,20,260,65),(150,75,210,110))
    frame = {'window_rect': (0,0,400,240), 'coordinate_space':'screen_physical',
             'registration_id': 'fixture-'+layout}
    def item(role, box):
        return {'role':role,'bbox':box,'registration_id':frame['registration_id'],
                'coordinate_space':'screen_physical','confidence':0.9}
    rows = [item('textbox',field), item('button',button), item('button',(340,190,380,230))]
    if distractor:
        rows.append(item('button',(205,105,240,139)))
    return build_scene_graph(app={'hwnd':1 if layout=='A' else 2,'pid':10},
                             frame=frame,visual=rows), field, button


class VirtualSurface:
    """Ground truth is held independently of the perceived node roles."""
    def __init__(self, field, button, destination, behavior='send'):
        self.field, self.button = field, button
        self.destination = destination
        self.behavior = behavior
        self.draft = ''
        self.messages = []
        self.dispatches = 0

    def snapshot(self):
        return {'scope':'SIMULATED_ONLY','destination':self.destination,
                'draft':self.draft,'messages':deepcopy(self.messages)}

    def type_into(self, box, text):
        if tuple(box) != self.field:
            return False
        self.draft = text
        return True

    def click(self, box):
        self.dispatches += 1
        if tuple(box) != self.button:
            return False
        if self.behavior != 'no_effect':
            text = self.draft
            self.draft = ''
            if self.behavior != 'clear':
                self.messages.append({'id':'new','text':text if self.behavior!='wrong_text' else 'wrong',
                                      'destination':self.destination if self.behavior!='wrong_destination' else 'other'})
                if self.behavior=='duplicate':
                    self.messages.append({'id':'duplicate','text':text,'destination':self.destination})
        return True


def exercise(layout, *, lesson=None, behavior='send'):
    scene, field, button = make_scene(layout)
    surface = VirtualSurface(field, button, 'local-fixture-'+layout, behavior)
    plan = propose_communication(scene, lesson=lesson)
    assert plan['status']=='CANDIDATE' and not plan['action_authorized']
    before = surface.snapshot()
    typed = surface.type_into(plan['input_bbox'],'audit report')
    prepared = surface.snapshot()
    submitted = surface.click(plan['submit_bbox'])
    after = surface.snapshot()
    receipt = {'scope':'SIMULATED_ONLY','observation_id':scene.observation_id,
               'input_id':plan['input_id'],'submit_id':plan['submit_id'],
               'authorized':True,'typed':typed,'submitted':submitted}
    experience = verify_simulated_communication(scene,plan,expected_text='audit report',
        destination=surface.destination,before=before,prepared=prepared,after=after,
        dispatch_receipt=receipt)
    return experience, plan, surface


def test_transfer_between_distinct_layouts_without_native_providers():
    exp_a, a, surface_a = exercise('A')
    lesson = consolidate_simulated_communication(exp_a)
    assert lesson and not lesson['execution_authorized']
    exp_b, b, surface_b = exercise('B',lesson=lesson)
    assert b['mode']=='TRANSFER' and a['input_bbox'] != b['input_bbox']
    assert a['submit_bbox'] != b['submit_bbox']
    assert exp_b.candidate()['learning_candidate']
    assert surface_a.dispatches == surface_b.dispatches == 1
    assert consolidate_simulated_communication(exp_b)==lesson
    assert 'bbox' not in str(lesson) and 'audit report' not in str(lesson)


@pytest.mark.parametrize('behavior',['clear','no_effect','wrong_text','wrong_destination','duplicate'])
def test_execution_or_effect_without_goal_never_consolidates(behavior):
    exp, plan, surface = exercise('A',behavior=behavior)
    assert exp.authorized_action['executed']
    assert not exp.goal_check['verified']
    assert not exp.candidate()['learning_candidate']
    assert consolidate_simulated_communication(exp) is None


def test_ambiguous_geometry_and_tampered_lesson_are_rejected():
    scene, _, _ = make_scene('A',distractor=True)
    assert propose_communication(scene)['status']=='AMBIGUOUS'
    scene, _, _ = make_scene('A')
    assert propose_communication(scene,lesson={'scope':'SIMULATED_ONLY'})['status']=='INVALID_LESSON'
