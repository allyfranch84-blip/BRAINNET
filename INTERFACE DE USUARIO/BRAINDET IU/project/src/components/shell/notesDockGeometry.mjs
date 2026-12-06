export function notesDockWidth(bounds,clientX,current=39){
 if(!bounds||!Number.isFinite(bounds.width)||bounds.width<=0||!Number.isFinite(bounds.right)||!Number.isFinite(clientX))return current;
 return Math.min(60,Math.max(28,Math.round(100*(bounds.right-clientX)/bounds.width)));
}
