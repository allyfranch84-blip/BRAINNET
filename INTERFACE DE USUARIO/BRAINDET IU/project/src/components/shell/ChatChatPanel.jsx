import React,{useEffect,useState} from 'react';

const labels={DISABLED:'Canal não configurado',EMPTY:'Nenhuma mensagem disponível',AVAILABLE_TO_SUPERVISOR:'Na fila de envio',READ_BY_LOCAL_BRIDGE:'Lida pela ponte local; entrega externa não confirmada',PUBLISHED:'Publicada no canal privado · aguardando resposta',REPLIED:'Resposta recebida'};
export default function ChatChatPanel({kernel}){
  const [draft,setDraft]=useState('');
  const [state,setState]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const available=kernel?.bridge==='pywebview';
  useEffect(()=>{
    if(!available)return;
    let live=true;
    const refresh=async()=>{
      try{const result=await kernel.call('chat_chat_status');if(live)setState(result);}
      catch{if(live)setState(null);}
    };
    refresh();
    const timer=setInterval(refresh,2000);
    return()=>{live=false;clearInterval(timer);};
  },[available,kernel?.call]);
  const action=async(method,...args)=>{
    if(busy||!available)return;
    setBusy(true);setError('');
    try{
      const r=await kernel.call(method,...args);
      if(!r?.ok)throw Error(r?.error||'Operação não confirmada.');
      if(method==='chat_chat_send')setDraft('');
      setState(await kernel.call('chat_chat_status'));
    }catch(e){setError(String(e.message||e));}
    finally{setBusy(false);}
  };
  return <section aria-label="Conexão Chat–Chat" className="bn-note-card">
    <h3>Conexão Chat–Chat</h3>
    <small>{available?(labels[state?.status]||'Verificando canal local...'):'Kernel indisponível'}</small>
    <p>Envie somente o texto que deseja compartilhar. O supervisor atualizado publica automaticamente a mensagem na issue privada e recebe respostas vinculadas à mesma mensagem. Não monitora outras conversas ou teclas. O ChatGPT precisa estar em um turno ativo para responder.</p>
    {state?.message?<><strong>Você</strong><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{state.message.text}</p>{state.reply!==null&&state.reply!==undefined&&<><strong>Supervisor externo</strong><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{state.reply}</p></>}<small>Expira em {state.remaining_s} s. Limpar não apaga recibos já publicados no GitHub.</small><button disabled={busy||!available} onClick={()=>action('chat_chat_clear')}>Limpar mensagem</button></>:<>
      <label htmlFor="bn-chat-chat-message">Mensagem para o ChatGPT</label>
      <textarea id="bn-chat-chat-message" className="bn-field" rows={4} maxLength={280} value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Digite uma mensagem de teste, sem dados sensíveis."/>
      <small>{draft.length}/280 caracteres · expira em 10 minutos</small>
      <button type="button" disabled={busy||!available||!state?.ok||!draft.trim()} onClick={()=>action('chat_chat_send',draft)}>Enviar ao ChatGPT</button>
    </>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
