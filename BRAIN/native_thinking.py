"""Forward only native local-model thinking, never reconstructed reasoning or structured proposals."""
import time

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

    def stream(self,events,check_active):
        completed=False
        try:
            for fragment in events:
                check_active()
                if fragment.get('channel')=='THINKING':
                    raw=fragment.get('text','')
                    self.received+=len(raw)
                    self.pending+=raw[:max(0,self.LIMIT-self.sent-len(self.pending))]
                    self._flush()
                else:
                    self._flush(True)
                if fragment.get('channel')=='OPERATIONAL':
                    completed=True
                yield fragment
        finally:
            try:
                self._flush(True)
                self._send('','COMPLETED' if completed else 'INCOMPLETE')
            finally:
                close=getattr(events,'close',None)
                if callable(close):close()
