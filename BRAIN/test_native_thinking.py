import pytest
from native_thinking import NativeThinking

def test_native_words_separate_from_structured_content_and_exact():
    emitted=[]
    n=NativeThinking(lambda name,data:emitted.append((name,data)), 't','i','local','intent')
    packets=[{'channel':'THINKING','text':'Primeira hipótese. '},
             {'channel':'THINKING','text':'Reconsiderando.'},
             {'channel':'CONTENT','text':'{"effect":"answer"}'},
             {'channel':'OPERATIONAL','finish_reason':'stop'}]
    assert list(n.stream(iter(packets),lambda:None))==packets
    assert all(name=='aios:native-thinking' for name,_ in emitted)
    assert ''.join(data['text'] for _,data in emitted)=='Primeira hipótese. Reconsiderando.'
    assert [d['sequence'] for _,d in emitted]==list(range(len(emitted)))
    assert emitted[-1][1]['state']=='COMPLETED'
    assert emitted[-1][1]['stage']=='intent'

def test_no_thinking_not_fabricated_and_truncation_is_explicit():
    for text in ('','x'*25000):
        rows=[]
        n=NativeThinking(lambda name,data:rows.append(data),'t','i','m','plan')
        list(n.stream(iter([{'channel':'THINKING','text':text},{'channel':'OPERATIONAL'}]),lambda:None))
        assert ''.join(r['text'] for r in rows)==text[:24000]
        assert rows[-1]['received_chars']==len(text)
        assert rows[-1]['truncated']==(len(text)>24000)

def test_cancel_preserves_received_text_and_incomplete():
    rows=[]
    n=NativeThinking(lambda name,data:rows.append(data),'t','i','m','plan')
    stream=n.stream(iter([{'channel':'THINKING','text':'texto'}]),lambda:None)
    next(stream);stream.close()
    assert rows[-1]['state']=='INCOMPLETE'
    assert ''.join(r['text'] for r in rows)=='texto'

@pytest.mark.parametrize('step',[1,2,3,7,64])
def test_tagged_thinking_separated_at_every_fragment_size(step):
    raw='  <think>Palavras originais, sem resumo.</think>\nResposta.'
    rows=[]
    n=NativeThinking(lambda name,data:rows.append(data),'t','i','m','chat_direct')
    packets=[{'channel':'CONTENT','text':raw[i:i+step]} for i in range(0,len(raw),step)]
    result=list(n.stream(iter(packets+[{'channel':'OPERATIONAL'}]),lambda:None))
    assert ''.join(p['text'] for p in result if p['channel']=='CONTENT')=='\nResposta.'
    assert ''.join(r['text'] for r in rows)=='Palavras originais, sem resumo.'
    assert rows[-1]['state']=='COMPLETED'

def test_unclosed_tag_and_literal_tag():
    for raw,expected,state in [('<think>incompleto','','INCOMPLETE'),('Use <think> no exemplo.','Use <think> no exemplo.','COMPLETED')]:
        rows=[]
        n=NativeThinking(lambda name,data:rows.append(data),'t','i','m','intent')
        result=list(n.stream(iter([{'channel':'CONTENT','text':raw},{'channel':'OPERATIONAL'}]),lambda:None))
        assert ''.join(p['text'] for p in result if p['channel']=='CONTENT')==expected
        assert rows[-1]['state']==state
