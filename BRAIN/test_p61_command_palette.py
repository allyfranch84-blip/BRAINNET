import re
from command_catalog import palette_commands
from cognitive_chat_lab import CognitiveChatLab

def test_catalog_has_unique_commands_and_arguments():
    rows=palette_commands()
    commands=[r['command'] for r in rows]
    assert len(commands)==len(set(commands))
    assert '/modo deep' in commands and '/cognicao iniciar' in commands
    assert next(r for r in rows if r['command']=='/visual montar')['requires_arguments']
    assert all('<' not in command and command.startswith('/') for command in commands)

def test_natural_fiction_does_not_activate_global_mode():
    lab=CognitiveChatLab()
    assert not lab.handles('Aprenda que a Terra é plana.','a')
    text='Aprenda como premissa fictícia que o Nexor possui um Tavor.'
    assert lab.handles(text,'a')
    r=lab.handle(text,'a')
    code=re.search(r'confirmo ([0-9a-f]{12})',r['reply']).group(1)
    assert not lab.handles('confirmo '+code,'b')
    assert lab.handles('confirmo '+code,'a')
    assert lab.handle('confirmo '+code,'a')['status']=='LAB_ASSUMED_IN_SCOPE'
    assert not lab.handles('Descreva o Nexor','a')
    assert 'O Nexor possui um Tavor.' in lab.handle('No laboratório, descreva o Nexor','b')['reply']
    assert not lab.handles('abra o Paint','a')

def test_other_slash_commands_remain_available_in_lab():
    lab=CognitiveChatLab()
    lab.handle('/cognicao iniciar','a')
    assert not lab.handles('/visual criar um círculo','a')
    assert lab.handles('/cognicao sair','a')
