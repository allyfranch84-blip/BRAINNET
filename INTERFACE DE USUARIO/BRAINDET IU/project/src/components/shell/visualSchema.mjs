import {validScene} from "./sceneSchema.mjs";
// Pure data validation; no HTML, script, URLs, CSS from payload or action callbacks.
const str=(v,n=100)=>typeof v==='string'&&v.trim().length>0&&v.length<=n&&!/[\u0000-\u001f]/.test(v);
const list=(v,min,max)=>Array.isArray(v)&&v.length>=min&&v.length<=max&&v.every(x=>x!==null&&typeof x==='object'&&!Array.isArray(x));
const rect=v=>Array.isArray(v)&&v.length===4&&v.every(x=>Number.isInteger(x)&&Math.abs(x)<=100000)&&v[2]>v[0]&&v[3]>v[1];
export function validVisual(v){
  if(!v||v.version!==1||!str(v.title))return false;
  if(v.type==='scene')return !!validScene(v);
  if(v.type==='perceptual_map'){
    const {cols,rows}=v;
    if(!Number.isInteger(cols)||!Number.isInteger(rows)||cols<2||cols>48||rows<2||rows>48)return false;
    const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[0-9a-f]+$/.test(s);
    return hex(v.color,cols*rows*6)&&hex(v.contrast,cols*rows*2)&&hex(v.edges,cols*rows*2)&&hex(v.spectrum,24*24*2);
  }
  if(v.type==='bar_chart')return str(v.unit,24)&&list(v.data,1,12)&&v.data.every(x=>str(x.label,72)&&typeof x.value==='number'&&Number.isFinite(x.value)&&x.value>=0&&x.value<=1e12);
  if(v.type==='line_chart')return str(v.unit,24)&&list(v.data,2,40)&&new Set(v.data.map(x=>x.label)).size===v.data.length&&v.data.some(x=>x.value!==null)&&v.data.every(x=>str(x.label,72)&&(x.value===null||(typeof x.value==='number'&&Number.isFinite(x.value)&&Math.abs(x.value)<=1e16)))&&(v.source===undefined||str(v.source,180));
  if(v.type==='simulation'){
    const fields={compound:{principal:[0,1000000],rate:[-20,30],years:[1,40]},projectile:{speed:[1,100],angle:[5,85],gravity:[1,30]},workflow:{tasks:[1,1000],reuse:[0,100],tokens:[0,10000]}};
    const f=Object.hasOwn(fields,v.model)?fields[v.model]:null;
    return !!f&&v.params&&typeof v.params==='object'&&!Array.isArray(v.params)&&Object.keys(v.params).length===Object.keys(f).length&&Object.entries(f).every(([key,[lo,hi]])=>typeof v.params[key]==='number'&&Number.isFinite(v.params[key])&&v.params[key]>=lo&&v.params[key]<=hi&&(!['years','tasks','reuse','tokens'].includes(key)||Number.isInteger(v.params[key])));
  }
  if(v.type==='diagram'){
    if(!list(v.nodes,1,12)||!list(v.edges,0,16)||!v.nodes.every(x=>str(x.id,32)&&str(x.label,72)))return false;
    const ids=new Set(v.nodes.map(x=>x.id));
    return ids.size===v.nodes.length&&v.edges.every(e=>ids.has(e.from)&&ids.has(e.to)&&e.from!==e.to);
  }
  if(v.type==='monitor_layout')return ['OBSERVED','PARTIAL','UNAVAILABLE','STALE','UNKNOWN'].includes(v.inventory_state??'UNKNOWN')&&list(v.monitors,1,8)&&list(v.windows,0,40)&&v.monitors.every(x=>str(x.label,72)&&rect(x.rect))&&v.windows.every(x=>str(x.label,72)&&rect(x.rect)&&typeof x.focused==='boolean')&&(v.cursors===undefined||(list(v.cursors,0,2)&&new Set(v.cursors.map(c=>c.id)).size===v.cursors.length&&v.cursors.every(c=>['human_0','agent_0'].includes(c.id)&&['OBSERVED','LAST_OBSERVED'].includes(c.status)&&Array.isArray(c.position)&&c.position.length===2&&c.position.every(Number.isInteger)&&v.monitors.some(m=>m.rect[0]<=c.position[0]&&c.position[0]<m.rect[2]&&m.rect[1]<=c.position[1]&&c.position[1]<m.rect[3]))));
  return false;
}
export function desktopBounds(monitors){
  const x=Math.min(...monitors.map(m=>m.rect[0])),y=Math.min(...monitors.map(m=>m.rect[1]));
  return [x,y,Math.max(...monitors.map(m=>m.rect[2]))-x,Math.max(...monitors.map(m=>m.rect[3]))-y];
}
