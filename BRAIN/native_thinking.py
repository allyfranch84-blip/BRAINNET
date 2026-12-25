"""Forward only native local-model thinking, never reconstructed reasoning or structured proposals."""
import time

class TaggedThinking:
    """Only a leading transport tag, never a tag inside an ordinary answer."""
    def __init__(self):
        self.mode='prefix'
        self.pending=''
    def feed(self,text):
        if self.mode=='answer':return [('CONTENT',text)] if text else []
        self.pending+=text
        if self.mode=='prefix':
            trimmed=self.pending.lstrip()
            if len(self.pending)<=128 and '<think>'.startswith(trimmed) and trimmed!='<think>':return []
            if trimmed.startswith('<think>'):
                self.mode='thinking'
                self.pending=trimmed[7:]
            else:
                self.mode='answer'
                result,self.pending=self.pending,''
                return [('CONTENT',result)] if result else []
        end=self.pending.find('</think>')
        if end>=0:
            thought,answer=self.pending[:end],self.pending[end+8:]
            self.mode='answer'
            self.pending=''
            return [(k,v) for k,v in [('THINKING',thought),('CONTENT',answer)] if v]
        held=next((n for n in range(min(7,len(self.pending)),0,-1)
                   if '</think>'.startswith(self.pending[-n:])),0)
        if held:thought,self.pending=self.pending[:-held],self.pending[-held:]
        else:thought,self.pending=self.pending,''
        return [('THINKING',thought)] if thought else []
    def finish(self):
        tail,self.pending=self.pending,''
        return [(('THINKING' if self.mode=='thinking' else 'CONTENT'),tail)] if tail else []

class NativeThinking:
    LIMIT = 24000
    def __init__(self, emit, task_id, inference_id, model, stage):
        self.emit=emit
        self.base=dict(task_id=task_id,inference_id=inference_id,model=model,stage=stage)
        self.received=0
        self.sent=0
        self.sequence=0
        self.pending=''
        self.last=time.monotonic()

    def _send(self,text,state):
        self.emit('aios:native-thinking',{**self.base,'sequence':self.sequence,
            'text':text,'state':state,'received_chars':self.received,
            'truncated':self.received>self.LIMIT})
        self.sequence+=1

    def _flush(self,force=False):
        if self.pending and (force or self.sent==0 or len(self.pending)>=160 or time.monotonic()-self.last>=.25):
            delta=self.pending
            self.pending=''
            self.sent+=len(delta)
            self.last=time.monotonic()
            self._send(delta,'STREAMING')

    def _observe(self,fragment):
        if fragment.get('channel')=='THINKING':
            raw=fragment.get('text','')
            self.received+=len(raw)
            self.pending+=raw[:max(0,self.LIMIT-self.sent-len(self.pending))]
            self._flush()
        else:self._flush(True)
        return fragment

    def stream(self,events,check_active):
        completed=False
        parser=TaggedThinking()
        try:
            for fragment in events:
                check_active()
                channel=fragment.get('channel')
                if channel=='CONTENT':
                    for kind,delta in parser.feed(fragment.get('text','')):
                        yield self._observe({**fragment,'channel':kind,'text':delta})
                    continue
                if channel=='OPERATIONAL':
                    for kind,delta in parser.finish():
                        yield self._observe({'channel':kind,'text':delta})
                    completed=parser.mode!='thinking'
                yield self._observe(fragment)
        finally:
            try:
                if parser.mode=='thinking':
                    for kind,delta in parser.finish():
                        self._observe({'channel':kind,'text':delta})
                self._flush(True)
                self._send('','COMPLETED' if completed else 'INCOMPLETE')
            finally:
                close=getattr(events,'close',None)
                if callable(close):close()

class ContentBatcher:
    """Coalesce only already-validated visible text, not model generation.

    First text is immediate; after that the GUI gets bounded small batches.
    The caller flushes before a channel change and the terminal event.
    Time bounds are evaluated on arriving fragments (no timer/thread).
    """
    def __init__(self,*,clock=time.monotonic,interval=.12,max_chars=96):
        self.clock=clock
        self.interval=interval
        self.max_chars=max_chars
        self.pending=''
        self.last=None

    def feed(self,text='',*,force=False):
        self.pending+=text
        now=self.clock()
        if not self.pending:return ''
        if not force and self.last is not None and len(self.pending)<self.max_chars and now-self.last<self.interval:
            return ''
        result,self.pending=self.pending,''
        self.last=now
        return result
