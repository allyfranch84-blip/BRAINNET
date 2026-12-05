// Presentation math only. Coordinates do not encode semantic similarity.
export function timestamp(value){
  if(typeof value==='number'&&Number.isFinite(value)&&value>0){
    const ms=value<1e11?value*1000:value;
    return ms<=8640000000000000?ms:null;
  }
  if(typeof value==='string'&&/^\d{4}-\d\d-\d\dT/.test(value)){
    const ms=Date.parse(value);return Number.isFinite(ms)?ms:null;
  }
  return null;
}
export function temporalIndex(data){
  const times=new Map(),edgeTimes=new Map();
  for(const n of data?.nodes||[]){
    const t=timestamp(n.recorded_at);
    if(t!==null)times.set(n.id,t);
  }
  for(const e of data?.edges||[]){
    const t=timestamp(e.recorded_at);
    if(t===null)continue;
    edgeTimes.set(e,t);
    for(const id of [e.source,e.target])times.set(id,Math.min(times.get(id)??Infinity,t));
  }
  return {times,edgeTimes,steps:[...new Set([...times.values(),...edgeTimes.values()])].sort((a,b)=>a-b)};
}
export function temporalSlice(nodes,edges,index,cut,includeUnknown){
  const ids=new Set(nodes.filter(n=>index.times.has(n.id)?index.times.get(n.id)<=cut:includeUnknown).map(n=>n.id));
  return {nodes:nodes.filter(n=>ids.has(n.id)),edges:edges.filter(e=>ids.has(e.source)&&ids.has(e.target)&&(index.edgeTimes.has(e)?index.edgeTimes.get(e)<=cut:includeUnknown))};
}
export function projectPoint(p,{yaw=0,pitch=0,roll=0,scale=1,pan=[0,0],flat=false}={}){
  let [x,y,z]=p;
  if(flat)z=0;
  else{
    [x,z]=[x*Math.cos(yaw)+z*Math.sin(yaw),z*Math.cos(yaw)-x*Math.sin(yaw)];
    [y,z]=[y*Math.cos(pitch)-z*Math.sin(pitch),y*Math.sin(pitch)+z*Math.cos(pitch)];
    [x,y]=[x*Math.cos(roll)-y*Math.sin(roll),x*Math.sin(roll)+y*Math.cos(roll)];
  }
  const depth=flat?1:900/(900+Math.max(-450,Math.min(1200,z*scale)));
  return [400+pan[0]+x*scale*depth,260+pan[1]+y*scale*depth,depth,z];
}
export function chooseLabels(items,{limit=36}={}){
  const placed=[],out=new Map();
  for(const item of [...items].sort((a,b)=>b.priority-a.priority||String(a.id).localeCompare(String(b.id)))){
    if(out.size>=limit&&!item.required)continue;
    const [x,y]=item.point;
    if(x<4||x>796||y<4||y>516)continue;
    const label=String(item.label).slice(0,40);
    const w=Math.min(250,Math.max(22,label.length*6.5+8)),h=16;
    const candidates=[[x+10,y-8],[x-w-10,y-8],[x-w/2,y-25],[x-w/2,y+10]];
    const box=candidates.map(([x0,y0])=>({x:x0,y:y0,w,h})).find(b=>b.x>=0&&b.y>=0&&b.x+b.w<=800&&b.y+h<=520&&!placed.some(q=>b.x<q.x+q.w+4&&b.x+b.w+4>q.x&&b.y<q.y+q.h+3&&b.y+b.h+3>q.y));
    if(box){placed.push(box);out.set(item.id,{...box,label});}
  }
  return out;
}
