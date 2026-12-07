export const catalog={
  "spatial": [
    "interface",
    "Espaço / cursor",
    "#68a9e5"
  ],
  "windows": [
    "interface",
    "Janelas",
    "#99bdf0"
  ],
  "uia": [
    "interface",
    "UIA",
    "#76cbd2"
  ],
  "visual_roi": [
    "vision",
    "Visão · região",
    "#44d7aa"
  ],
  "microphone": [
    "audio",
    "Audição · microfone",
    "#e98cdb"
  ],
  "audio_output": [
    "audio",
    "Audição · saída",
    "#b88aff"
  ],
  "motor": [
    "motor",
    "Motor · ponteiro",
    "#ff8d76"
  ],
  "moac": [
    "memory",
    "MOAC · recuperação",
    "#efc16c"
  ],
  "situation": [
    "memory",
    "Memória situacional",
    "#dd9d54"
  ],
  "task": [
    "reasoning",
    "Tarefas",
    "#b1a2ff"
  ],
  "reasoning": [
    "reasoning",
    "Inferência",
    "#9b8bff"
  ],
  "memory_expression": [
    "memory",
    "Expressão de memória",
    "#f3d895"
  ],
  "procedural_expression": [
    "reasoning",
    "Expressão procedural",
    "#92a7f3"
  ],
  "model_expression": [
    "reasoning",
    "Expressão do modelo",
    "#e3a1c8"
  ],
  "audio_lifecycle": [
    "audio",
    "Estado do microfone",
    "#e7b8ef"
  ],
  "interface_scene": [
    "interface",
    "Cena da interface",
    "#78e1ed"
  ]
};
export function buildActivity(snapshot,catalog){
 const bins=60, step=500, output=[];
 const temporal=snapshot?.temporal?.history||{};
 const timeline=Array.isArray(snapshot?.timeline?.events)?snapshot.timeline.events:[];
 for(const [id,[group,label,color]] of Object.entries(catalog)){
  const isSensor=Object.hasOwn(temporal,id);
  const rows=isSensor?temporal[id]:timeline.filter(e=>e.group===(id==='interface_scene'?'interface':id));
  if(!Array.isArray(rows)||!rows.length)continue;
  const values=Array(bins).fill(0), details=Array.from({length:bins},()=>({}));
  let newest=Infinity;
  for(const e of rows){
   if(!Number.isFinite(e.age_ms)||e.age_ms<0||e.age_ms>=bins*step)continue;
   const i=bins-1-Math.floor(e.age_ms/step);
   values[i]++;newest=Math.min(newest,e.age_ms);
   const kind=String(e.status||e.kind||'UNKNOWN').slice(0,48);
   details[i][kind]=(details[i][kind]||0)+1;
  }
  if(!Number.isFinite(newest))continue;
  const peaks=values.flatMap((v,i)=>v>0&&v>=(values[i-1]??0)&&v>(values[i+1]??0)?[{index:i,value:v,age_start_ms:(bins-1-i)*step,age_end_ms:(bins-i)*step,states:details[i]}]:[]).sort((a,b)=>b.value-a.value||b.index-a.index);
  output.push({id,group,label,color,real:values,imag:Array(bins).fill(0),dimensions:bins,sequence:snapshot?.temporal?.sequence||0,age_ms:newest,metric:'events_per_500ms',axis:'time',peaks,details,source:isSensor?'temporal_receipts':'bridge_events'});
 }
 return output;
}
