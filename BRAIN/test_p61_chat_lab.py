from unittest.mock import Mock
from cognitive_chat_lab import CognitiveChatLab

def teach(lab, text, chat="a"):
    return lab.handle(text, chat)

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

def test_direct_learning_and_cross_chat_scope():
    lab=CognitiveChatLab();lab.handle("/cognicao iniciar","a")
    r=lab.handle("Aprenda que o Nexor possui um Tavor.","a")
    assert r["status"]=="LAB_ASSUMED_IN_SCOPE"
    assert "confirmo" not in r["reply"]
    assert lab.handles("Descreva o Nexor","b")
    assert "Tavor" in lab.handle("Descreva o Nexor","b")["reply"]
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
    r=b.send_command("Aprenda como premissa fictícia que o Nexor possui um Tavor.")
    assert r["status"]=="LAB_ASSUMED_IN_SCOPE"
    r=b.send_command("O Nexor possui um Lumis.")
    assert r["status"]=="LAB_ASSUMED_IN_SCOPE"
    r=b.send_command("Descreva o Nexor")
    assert r["status"]=="LAB_ASSUMED_IN_SCOPE"
    assert r["task_budget"]["inference_calls_used"]==0
    assert "O Nexor possui um Tavor." in r["reply"]
    assert "O Nexor possui um Lumis." in r["reply"]
    b._budgeted_conversation.assert_not_called()
