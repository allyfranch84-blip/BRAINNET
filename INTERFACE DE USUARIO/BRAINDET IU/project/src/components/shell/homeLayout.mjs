export function orderedIds(saved,available){
 const known=new Set(available),seen=new Set(),out=[];
 for(const id of [...(Array.isArray(saved)?saved:[]),...available]){
  if(known.has(id)&&!seen.has(id)){seen.add(id);out.push(id);}
 }
 return out;
}
export function moveTile(order,source,target){
 const a=order.indexOf(source),b=order.indexOf(target);
 if(a<0||b<0||a===b)return order;
 const next=[...order];next.splice(a,1);next.splice(b,0,source);return next;
}
export function validLayout(value){
 if(!value||typeof value!=="object"||Array.isArray(value)||Object.keys(value).some(k=>!["system","skills"].includes(k)))return {};
 const result={};
 for(const k of ["system","skills"]){if(Array.isArray(value[k]))result[k]=[...new Set(value[k].filter(x=>typeof x==="string"&&x.length>0&&x.length<=240))].slice(0,300);}
 return result;
}
