import React from "react";
import ThemePicker from "./ThemePicker";
import RemoteChatLauncher from "./RemoteChatLauncher";
export default function SettingsPage({theme,onToggleTheme,browserPreference,onBrowserPreference,browserPreferenceError,autoMemory,onAutoMemory,lite,onLite,showPointers,onShowPointers,onHotbar,kernel,homeLayout,onBack}){
 const card={border:"1px solid var(--edge)",borderRadius:16,padding:18,background:"var(--glass)",display:"flex",flexDirection:"column",gap:14};
 const line={display:"flex",alignItems:"center",justifyContent:"space-between",gap:14,flexWrap:"wrap"};
 return <div className="bn-workspace-settings" style={{height:"100%",overflowY:"auto",padding:12,display:"flex",flexDirection:"column",gap:16}}>
  <header style={line}><div><h1 style={{fontSize:34,fontWeight:300}}>Configurações</h1><p style={{opacity:.7}}>Preferências e conexões da BRAINNET</p></div><button className="bn-field" onClick={onBack}>Voltar ao início</button></header>
  <section style={card}><h2 style={{fontSize:20}}>Aparência e desempenho</h2>
   <label style={line}>Tema <ThemePicker theme={theme} onToggle={onToggleTheme}/></label>
   <label style={line}><span>Modo leve<small style={{display:"block",opacity:.7}}>Reduz efeitos visuais da interface</small></span><input type="checkbox" checked={lite} onChange={e=>onLite(e.target.checked)}/></label>
   <label style={line}>Indicadores de ações <input type="checkbox" checked={showPointers} onChange={e=>onShowPointers(e.target.checked)}/></label>
   <div style={line}><span>Hotbar</span><button className="bn-field" disabled={kernel.bridge!=="pywebview"} onClick={onHotbar}>Abrir Hotbar</button></div>
  </section>
  <section style={card}><h2 style={{fontSize:20}}>Cognição e navegação</h2>
   <label style={line}><span>Memória seletiva automática<small style={{display:"block",opacity:.7}}>Registra preferências e objetivos explícitos como notas locais.</small></span><input type="checkbox" checked={autoMemory} onChange={e=>onAutoMemory(e.target.checked)}/></label>
   <label style={line}>Navegador padrão <select className="bn-field" value={browserPreference} onChange={e=>onBrowserPreference(e.target.value)}><option value="ask">Perguntar</option><option value="internal">Interno por padrão</option></select></label>
   {browserPreferenceError&&<p role="alert">{browserPreferenceError}</p>}
  </section>
  <section style={card}><h2 style={{fontSize:20}}>ChatGPT e colaboração</h2><RemoteChatLauncher kernel={kernel}/></section>
  <section style={card}><h2 style={{fontSize:20}}>Organização da Home</h2><p>Arraste os blocos para reorganizá-los dentro de Sistema ou Habilidades.</p><button className="bn-field" disabled={!homeLayout.ready} onClick={homeLayout.reset}>Restaurar disposição original</button>{homeLayout.notice&&<small role="status">{homeLayout.notice}</small>}</section>
 </div>;
}
