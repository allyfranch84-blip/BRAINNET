// Visibility is separate from the session registry.
export function selectTerminal(visible,id,active,split=false){
 if(visible.includes(id))return visible;
 if(!visible.length)return [id];
 if(split&&visible.length<3)return [...visible,id];
 if(split)return visible;
 const index=visible.indexOf(active);
 return visible.map((v,i)=>i===(index<0?visible.length-1:index)?id:v);
}
export function closeTerminal(visible,id,remaining){const next=visible.filter(x=>x!==id);return next.length?next:remaining.slice(0,1);}
