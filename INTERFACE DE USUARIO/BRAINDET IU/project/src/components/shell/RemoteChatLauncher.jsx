import React, {useState} from 'react';
import EvaluationHistory from './EvaluationHistory';

export default function RemoteChatLauncher({kernel}) {
  const [message,setMessage]=useState('');
  const [historyOpen,setHistoryOpen]=useState(false);
  const [busy,setBusy]=useState(false);
  const open=async mode=>{
    if(busy||kernel.bridge!=='pywebview')return;
    setBusy(true);setMessage('');
    try{
      const result=await kernel.call('open_chatgpt',mode);
      setMessage(result?.ok?'Abertura solicitada. Faça login no site oficial, se necessário. A sessão e a conexão com o GitHub ainda não foram verificadas.':(result?.error||'Abertura não confirmada.'));
    }catch{setMessage('Ponte do Kernel indisponível.');}
    finally{setBusy(false);}
  };
  return <div className="bn-actions" aria-label="ChatGPT remoto">
    <button type="button" disabled={busy||kernel.bridge!=='pywebview'} onClick={()=>open('isolated')} title="Site oficial em janela isolada, sem acesso à ponte local">Iniciar ChatGPT</button>
    <button type="button" disabled={busy||kernel.bridge!=='pywebview'} onClick={()=>open('browser')} title="Usar navegador padrão se o login da janela isolada não funcionar">ChatGPT no navegador</button>
    <button type="button" disabled={kernel.bridge!=='pywebview'} onClick={()=>setHistoryOpen(true)}>Histórico ChatGPT ↔ BRAINNET</button>
    {historyOpen&&<EvaluationHistory kernel={kernel} onClose={()=>setHistoryOpen(false)}/>}
    {message&&<span role="status">{message}</span>}
  </div>;
}
