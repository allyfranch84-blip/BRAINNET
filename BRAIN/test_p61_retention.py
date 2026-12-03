from cognitive_chat_lab import CognitiveChatLab
from abstract_understanding import DAY

def test_automatic_teaching_and_vague_decay():
    now=[0]
    lab=CognitiveChatLab(clock=lambda:now[0])
    assert lab.handle("Aprenda como premissa fictícia que o Nexor possui um Tavor.","a")["status"]=="LAB_ASSUMED_IN_SCOPE"
    now[0]=8*DAY
    result=lab.handle("No laboratório, descreva o Nexor.","a")
    assert result["status"]=="LAB_VAGUE" and "Tavor" not in result["reply"]
    now[0]=38*DAY
    assert lab.handle("No laboratório, descreva o Nexor.","a")["status"]=="LAB_UNKNOWN"

def test_retrieval_strengthens_only_returned_relations():
    now=[0];lab=CognitiveChatLab(clock=lambda:now[0])
    lab.handle("/cognicao iniciar","a")
    lab.handle("Aprenda que o Nexor possui um Tavor.","a")
    lab.handle("Aprenda que o Zeron possui um Lumis.","a")
    now[0]=6*DAY
    assert lab.handle("Descreva o Nexor","a")["status"]=="LAB_ASSUMED_IN_SCOPE"
    now[0]=8*DAY
    assert lab.handle("Descreva o Zeron","a")["status"]=="LAB_VAGUE"
    assert lab.handle("Descreva o Nexor","a")["status"]=="LAB_ASSUMED_IN_SCOPE"

def test_conflict_retained_and_partial_memory_disclosed():
    now=[0];lab=CognitiveChatLab(clock=lambda:now[0])
    lab.handle("/cognicao iniciar","a")
    lab.handle("Aprenda que o Nexor possui um Tavor.","a")
    lab.handle("Aprenda que o Zeron possui um Lumis.","a")
    lab.handle("Aprenda que o Zeron não possui um Lumis.","a")
    now[0]=8*DAY
    lab.handle("Aprenda que o Nexor possui um Vantis.","a")
    r=lab.handle("Descreva o Nexor","a")
    assert "Vantis" in r["reply"] and "incompleta" in r["reply"] and "Tavor" not in r["reply"]
    assert lab.handle("Descreva o Zeron","a")["status"]=="LAB_CONFLICT"

def test_statement_is_not_verified_and_does_not_hijack_general_chat():
    lab=CognitiveChatLab()
    r=lab.handle("Aprenda que a Terra é plana.","a")
    assert r["status"]=="LAB_DECLARED_IN_SCOPE" and not r["goal_verified"]
    assert not lab.handles("Explique a Terra","a")
    r=lab.handle("O que te ensinei sobre a Terra?","a")
    assert "não verificada" in r["reply"]
    assert lab.handle("No laboratório, descreva a Terra","a")["status"]=="LAB_UNKNOWN"

def test_demo_does_not_mutate_real_memory():
    lab=CognitiveChatLab()
    r=lab.handle("Simule o esquecimento de uma memória","a")
    assert r["status"]=="LAB_SIMULATED" and "lembrança vaga" in r["reply"]
    assert "Relações detalhadas: 0; lembranças vagas: 0" in lab.handle("/cognicao status","a")["reply"]
