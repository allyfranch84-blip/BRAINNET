export const activeLabels={visual_peripheral:'Visão contínua',generation:'Geração ativa',binding:'Associação ativa',unbinding:'Recuperação ativa',bundling:'Superposição ativa',phase:'Fase ativa',active_total:'Campo composto'};
export const activeGroups={vision:'Visão',encoding:'Codificação',association:'Associação',composition:'Composição',phase:'Transformação',total:'Campo composto'};
export const activeColors={visual_peripheral:'#42e6b5',generation:'#79b9ff',binding:'#9b8bff',unbinding:'#58d9d7',bundling:'#c3caff',phase:'#ee9ada',active_total:'#eabf6c'};
const groupById={visual_peripheral:'vision',generation:'encoding',binding:'association',unbinding:'association',bundling:'composition',phase:'phase',active_total:'total'};
export function buildActiveChannels(snapshot){
 const a=snapshot?.active;
 if(a?.schema!=='waves.active.v1'||a.status!=='EXPERIMENTAL'||!Number.isInteger(a.dimensions)||a.dimensions<1||a.dimensions>16384||!Array.isArray(a.channels))return [];
 const seen=new Set(),out=[];
 const add=(id,p,sequence,age)=>{
  if(!Object.hasOwn(groupById,id)||seen.has(id)||!p||!Array.isArray(p.real)||!Array.isArray(p.imag)||!Array.isArray(p.indices)||p.real.length<1||p.real.length>128||p.real.length!==p.imag.length||p.real.length!==p.indices.length||!p.real.every(Number.isFinite)||!p.imag.every(Number.isFinite)||!p.indices.every((x,i)=>Number.isInteger(x)&&x>=0&&x<a.dimensions&&(!i||x>p.indices[i-1]))||!Number.isFinite(age)||age<0||!Number.isFinite(sequence))return;
  seen.add(id);out.push({id,group:groupById[id],real:p.real,imag:p.imag,indices:p.indices,dimensions:a.dimensions,sequence,age_ms:age,revision:sequence+':'+age,rms:p.rms});
 };
 for(const c of a.channels.slice(0,6))if(c)add(c.operation,c,c.sequence,c.age_ms);
 if(out.length)add('active_total',a.field,a.sequence,Math.min(...out.map(c=>c.age_ms)));
 return out;
}
