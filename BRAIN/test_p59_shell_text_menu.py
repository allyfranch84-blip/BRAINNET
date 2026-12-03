from types import SimpleNamespace
from shell_text_menu import same_shell,configure_text_menu

class Signal:
    def __init__(self):self.handlers=[]
    def __iadd__(self,handler):self.handlers.append(handler);return self
    def __isub__(self,handler):self.handlers.remove(handler);return self

URL='http://127.0.0.1:5197/'
def test_text_menu_is_local_and_devtools_remain_disabled():
    settings=SimpleNamespace(AreDevToolsEnabled=True,AreDefaultContextMenusEnabled=False)
    core=SimpleNamespace(Source=URL,Settings=settings,ContextMenuRequested=Signal())
    handler=configure_text_menu(core,URL)
    assert handler and settings.AreDefaultContextMenusEnabled and not settings.AreDevToolsEnabled
    for editable,selection,blocked in [(True,False,False),(False,True,False),(False,False,True)]:
        e=SimpleNamespace(ContextMenuTarget=SimpleNamespace(IsEditable=editable,HasSelection=selection),Handled=False)
        handler(None,e)
        assert e.Handled==blocked
    core.Source='https://example.org/'
    e=SimpleNamespace(ContextMenuTarget=SimpleNamespace(IsEditable=True,HasSelection=True),Handled=False)
    handler(None,e)
    assert e.Handled
    assert configure_text_menu(core,URL) is None

def test_shell_origin_is_exact():
    assert same_shell(URL+'chat',URL)
    assert not same_shell('http://127.0.0.1:5198/',URL)
    assert not same_shell('http://localhost:5197/',URL)
    assert not same_shell('http://user@127.0.0.1:5197/',URL)
