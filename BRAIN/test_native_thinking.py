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
