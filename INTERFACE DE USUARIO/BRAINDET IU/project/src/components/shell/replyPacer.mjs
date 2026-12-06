// Presentation scheduler: holds latest received text; never calls the Kernel.
export function createReplyPacer({initial="",requestFrame,cancelFrame,advance,onText}){
 let shown=initial,target=initial,visible=true,immediate=false,frame=null,disposed=false,generation=0;
 const cancel=()=>{generation++;if(frame!==null){cancelFrame(frame);frame=null;}};
 const publish=next=>{if(next!==shown){shown=next;onText(next);}};
 const schedule=()=>{
  if(disposed||!visible||frame!==null||shown===target)return;
  if(immediate){publish(target);return;}
  const ticket=++generation;
  frame=requestFrame(()=>{
   if(disposed||ticket!==generation)return;
   frame=null;
   if(!visible)return;
   publish(advance(shown,target,immediate));
   schedule();
  });
 };
 return {
  update(next){if(disposed)return;target=next;schedule();},
  mode({visible:nextVisible,immediate:nextImmediate}){
   if(disposed)return;
   visible=nextVisible;immediate=nextImmediate;
   if(!visible||immediate)cancel();
   schedule();
  },
  dispose(){disposed=true;cancel();}
 };
}
