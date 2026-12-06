from types import SimpleNamespace

from operations_status import integration_inventory


def test_minimal_inventory_separates_lazy_and_inactive():
    kernel = SimpleNamespace(minimal_mode=True, vsa=object(), eye=object(), pdag=None)
    bridge = SimpleNamespace(_moac_focus=object(), _ear=object(), _embedded_browser=None)
    report = integration_inventory(kernel, bridge)
    states = report['subsystems']
    assert report['profile'] == 'MINIMAL'
    assert report['runtime_verified'] is False
    assert states['fhrr'] == states['uia'] == states['moac_focus'] == states['microphone'] == 'INITIALIZED'
    assert states['pdag'] == states['router'] == 'NOT_INITIALIZED'
    assert states['vision'] == states['hmem'] == states['browser_host'] == 'LAZY_NOT_INITIALIZED'


def test_inventory_is_fresh_without_activation():
    kernel = SimpleNamespace(minimal_mode=False, pdag=object(), rem_engine=object(), rem_maintenance_enabled=False)
    bridge = SimpleNamespace()
    before = integration_inventory(kernel, bridge)
    kernel.vision = object()
    after = integration_inventory(kernel, bridge)
    assert before['profile'] == 'FULL'
    assert before['subsystems']['pdag'] == before['subsystems']['rem'] == 'INITIALIZED'
    assert before['rem_maintenance_enabled'] is False
    assert before['subsystems']['vision'] == 'LAZY_NOT_INITIALIZED'
    assert after['subsystems']['vision'] == 'INITIALIZED'
    assert vars(bridge) == {}


def test_no_properties_or_factories_are_called():
    class Kernel:
        @property
        def vision(self):
            raise AssertionError('unexpected lazy activation')

    report = integration_inventory(Kernel(), SimpleNamespace())
    assert report['profile'] == 'UNKNOWN'
    assert report['subsystems']['vision'] == 'LAZY_NOT_INITIALIZED'
    assert report['scope'] == 'INSTANCE_INVENTORY_ONLY'
