import React from "react";
function classify(error){
 const msg=typeof error?.message==="string"?error.message:"";
 if(/does not provide an export|not exported|named export/i.test(msg))return "MODULE_EXPORT";
 if(/failed to fetch dynamically imported module|importing a module script failed|loading chunk/i.test(msg))return "MODULE_LOAD";
 if(error?.name==="SyntaxError")return "SYNTAX_ERROR";
 if(error?.name==="ReferenceError")return "REFERENCE_ERROR";
 if(error?.name==="TypeError")return "TYPE_ERROR";
 return "OTHER_RENDER_ERROR";
}
export default class GuiRecoveryBoundary extends React.Component{
 constructor(props){super(props);this.state={failed:false,detail:"",code:null};}
 static getDerivedStateFromError(error){return {failed:true,detail:String(error?.message||error).slice(0,600),code:classify(error)};}
 componentDidCatch(error){
  console.error("[BRAINNET GUI]",this.props.scope,error);
  const code=classify(error);
  const report=()=>{try{window.pywebview?.api?.gui_health?.(this.props.scope==="editor"?"EDITOR_ERROR":"RENDER_ERROR",code);}catch{}};
  if(window.pywebview?.api)report();else window.addEventListener("pywebviewready",report,{once:true});
 }
 render(){
  if(!this.state.failed)return this.props.children;
  return <section role="alert" style={{padding:24,margin:16,background:"#192232",color:"#edf3fa",borderRadius:12,fontFamily:"system-ui"}}>
   <h1 style={{fontSize:23}}>Não foi possível carregar {this.props.scope==="editor"?"o editor":"a interface"}.</h1>
   <p>O Kernel pode continuar ativo. Diagnóstico: {this.state.code}</p>
   <details open><summary>Erro técnico local</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",userSelect:"text"}}>{this.state.detail}</pre></details>
   {this.props.onBack&&<button type="button" onClick={this.props.onBack}>Voltar à Home</button>}
   <button type="button" style={{marginLeft:12}} onClick={()=>window.location.reload()}>Recarregar interface</button>
  </section>;
 }
}
