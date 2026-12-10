"""Recovery policy tests without Ollama, GUI, GPU or operational databases."""
import threading
import time

from adaptive_resource_controller import ExecutionLimits, SharedTaskBudget
from conversation_policy import reasoning_recovery_cap, reasoning_recovery_prompt
from conversation_router import conversation_prompt, conversation_messages

def budget(tokens=2048,calls=2,seconds=60):
    return SharedTaskBudget('test','BALANCED',time.monotonic()+seconds,
        threading.Event(),ExecutionLimits(1,calls,1,tokens))

def test_recovery_requires_terminal_and_remaining_budget():
    b=budget()
    op=b.begin_inference(estimated_tokens=1400)
    assert reasoning_recovery_cap(b)==0
    b.finish_inference(op,confirmed=True)
    assert reasoning_recovery_cap(b)==648
    b.begin_inference(estimated_tokens=648)
    assert reasoning_recovery_cap(b)==0

def test_recovery_blocks_cancel_expiry_unconfirmed_or_exhausted():
    for b in (budget(seconds=2),budget(tokens=127),budget(calls=0)):
        assert reasoning_recovery_cap(b)==0
    b=budget()
    b.cancellation_event.set()
    assert reasoning_recovery_cap(b)==0
    b=budget()
    op=b.begin_inference(estimated_tokens=300)
    b.finish_inference(op,confirmed=False)
    assert reasoning_recovery_cap(b)==0

def test_recovery_prompt_preserves_literal_question_without_runtime_dump():
    assert 'como fazer macarrão' in reasoning_recovery_prompt('como fazer macarrão')
    assert 'desktop_cursor' not in reasoning_recovery_prompt('como fazer macarrão')

def test_leaked_reasoning_remains_in_archive_but_not_model_context():
    history=[{'role':'ai','text':'Thinking Process: private diagnostic'},
             {'role':'user','text':'pedido anterior'}]
    assert 'private diagnostic' not in conversation_prompt('oi',history)
    assert all('private diagnostic' not in row['content'] for row in conversation_messages('oi',history))
    assert history[0]['text'].startswith('Thinking Process:')
