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
  "visual_peripheral": ["vision","Visão contínua","#42e6b5"],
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
  "hmem_recall": ["memory","HMEM · recuperação","#d8b56a"],
  "hmem_record": ["memory","HMEM · registro","#e1a95f"],
  "pdag_recall": ["memory","P-DAG · recuperação","#8dcfaa"],
  "pdag_update": ["memory","P-DAG · atualização","#6ebc94"],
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
  let newest=Infinity,firstBin=bins;
  for(const e of rows){
   if(!Number.isFinite(e.age_ms)||e.age_ms<0||e.age_ms>=bins*step)continue;
   const i=bins-1-Math.floor(e.age_ms/step);
   values[i]++;newest=Math.min(newest,e.age_ms);firstBin=Math.min(firstBin,i);
   const kind=String(e.status||e.kind||'UNKNOWN').slice(0,48);
   details[i][kind]=(details[i][kind]||0)+1;
  }
  if(!Number.isFinite(newest))continue;
  const peaks=values.flatMap((v,i)=>v>0&&v>=(values[i-1]??0)&&v>(values[i+1]??0)?[{index:i,value:v,age_start_ms:(bins-1-i)*step,age_end_ms:(bins-i)*step,states:details[i]}]:[]).sort((a,b)=>b.value-a.value||b.index-a.index);
  output.push({id,group,label,color,real:values,imag:Array(bins).fill(0),dimensions:bins,sequence:snapshot?.temporal?.sequence||0,age_ms:newest,metric:'events_per_500ms',axis:'time',firstBin,peaks,details,source:isSensor?'temporal_receipts':'bridge_events'});
 }
 return output;
}

export const signalSpecs=[
 {source:'visual_peripheral',key:'activation',label:'Gênese · ativação',max:1,unit:'%'},
 {source:'visual_peripheral',key:'target_fps',label:'Gênese · frequência alvo',max:6,unit:'fps'},
 {source:'visual_peripheral',key:'peripheral_change',metric:'changed_fraction',label:'Gênese · células alteradas',max:1,unit:'%'},
 {source:'visual_roi',key:'changed_fraction',label:'Visão · células alteradas',max:1,unit:'%'},
 {source:'visual_roi',key:'mean_delta',label:'Visão · diferença média de cinza',max:255,unit:'/255'},
 {source:'audio_output',key:'rms',label:'Áudio · RMS',max:1,unit:'FS'},
 {source:'audio_output',key:'peak',label:'Áudio · pico PCM',max:1,unit:'FS'},
];
export function buildSignals(snapshot){
 return signalSpecs.map(spec=>({...spec,points:(snapshot?.temporal?.history?.[spec.source]||[]).flatMap(e=>{
  const value=e.metrics?.[spec.metric??spec.key];
  return Number.isFinite(value)&&value>=0&&value<=spec.max&&Number.isFinite(e.age_ms)&&e.age_ms>=0&&e.age_ms<30000
    ?[{age_ms:e.age_ms,value,status:e.status,sequence:e.sequence}]:[];
 })}));
}

