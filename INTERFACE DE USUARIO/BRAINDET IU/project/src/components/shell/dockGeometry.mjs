export function dockDrag(bounds,clientX){
 if(!bounds||!Number.isFinite(bounds.width)||bounds.width<=0||!Number.isFinite(bounds.right)||!Number.isFinite(clientX))return {mode:'split',width:39};
 const percent=100*(bounds.right-clientX)/bounds.width;
 if(percent<19)return {mode:'compact'};
 return {mode:'split',width:Math.min(62,Math.max(20,Math.round(percent)))};
}
