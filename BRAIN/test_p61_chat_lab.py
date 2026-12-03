import re
from unittest.mock import Mock
from cognitive_chat_lab import CognitiveChatLab

def teach(lab, text, chat="a"):
    result = lab.handle(text, chat)
    code = re.search(r"confirmo ([0-9a-f]{12})", result["reply"]).group(1)
    return lab.handle("confirmo "+code, chat)

def test_chat_natural_learning_and_composition():
    lab=CognitiveChatLab()
    assert not lab.handles("Descreva o Nexor","a")
    lab.handle("/cognicao iniciar","a")
    assert lab.handle("Descreva o Nexor","a")["status"]=="LAB_UNKNOWN"
    assert teach(lab,"Aprenda que o Nexor possui um Tavor.")["status"]=="LAB_ASSUMED_IN_SCOPE"
    assert teach(lab,"Aprenda que o Nexor possui um Lumis.")["status"]=="LAB_ASSUMED_IN_SCOPE"
    result=lab.handle("Quais componentes o Nexor possui?","a")
    assert result["reply"].startswith("O Nexor possui um Lumis. O Nexor possui um Tavor.")
    assert not result["goal_verified"] and not result["dispatched"]

def test_confirmation_and_cross_chat_isolation():
    lab=CognitiveChatLab();lab.handle("/cognicao iniciar","a")
    r=lab.handle("Aprenda que o Nexor possui um Tavor.","a")
    code=re.search(r"confirmo ([0-9a-f]{12})",r["reply"]).group(1)
    assert not lab.handles("confirmo "+code,"b")
    lab.handle("/cognicao iniciar","b")
    assert lab.handle("confirmo "+code,"b")["status"]=="LAB_CONFIRMATION_REQUIRED"
    assert lab.handle("Descreva o Nexor","b")["status"]=="LAB_UNKNOWN"
    teach(lab,"Aprenda que o Nexor possui um Tavor.","b")
    lab.handle("/cognicao iniciar","c")
    assert "Tavor" in lab.handle("Descreva o Nexor","c")["reply"]
    assert CognitiveChatLab().handle("/cognicao status","c")["reply"].startswith("Inativo")

def test_conflict_and_no_action_fallback():
    lab=CognitiveChatLab();lab.handle("/cognicao iniciar","a")
    teach(lab,"Aprenda que o Nexor possui um Tavor.")
    assert teach(lab,"Aprenda que o Nexor não possui um Tavor.")["status"]=="LAB_CONFLICT"
    assert lab.handle("Descreva o Nexor","a")["status"]=="LAB_CONFLICT"
    assert lab.handle("abra o Paint","a")["status"]=="LAB_UNSUPPORTED"
    lab.handle("/cognicao sair","a")
    assert not lab.handles("abra o Paint","a")

def test_bridge_real_send_command_without_inference():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM proibido"))
    b._active_workspace_chat="a"
    b.send_command("/cognicao iniciar")
    r=b.send_command("Aprenda que o Nexor possui um Tavor.")
    code=re.search(r"confirmo ([0-9a-f]{12})",r["reply"]).group(1)
    b.send_command("confirmo "+code)
    r=b.send_command("Descreva o Nexor")
    assert r["status"]=="LAB_ASSUMED_IN_SCOPE"
    assert r["task_budget"]["inference_calls_used"]==0
    assert "O Nexor possui um Tavor." in r["reply"]
    b._budgeted_conversation.assert_not_called()
