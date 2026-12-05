import React from "react";
export default class GuiRecoveryBoundary extends React.Component{
 constructor(props){super(props);this.state={failed:false};}
 static getDerivedStateFromError(){return {failed:true};}
 componentDidCatch(error){
  console.error("[BRAINNET GUI]",this.props.scope,error);
  const report=()=>{try{window.pywebview?.api?.gui_health?.(this.props.scope==="editor"?"EDITOR_ERROR":"RENDER_ERROR");}catch{}};
  report();window.addEventListener("pywebviewready",report,{once:true});
 }
 render(){
  if(!this.state.failed)return this.props.children;
  return <section role="alert" style={{padding:24,margin:16,background:"#192232",color:"#edf3fa",borderRadius:12,fontFamily:"system-ui"}}>
   <h1 style={{fontSize:23}}>Não foi possível carregar {this.props.scope==="editor"?"o editor":"a interface"}.</h1>
   <p>O Kernel pode continuar ativo. Consulte o console da GUI para o diagnóstico técnico.</p>
   {this.props.onBack&&<button type="button" onClick={this.props.onBack}>Voltar à Home</button>}
   <button type="button" style={{marginLeft:12}} onClick={()=>window.location.reload()}>Recarregar interface</button>
  </section>;
 }
}
