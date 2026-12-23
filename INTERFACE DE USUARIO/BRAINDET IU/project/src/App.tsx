import {lazy,Suspense,useEffect} from 'react';
import GuiRecoveryBoundary from './components/shell/GuiRecoveryBoundary';

const MasterShell=lazy(()=>import('@/components/MasterShell_(1)'));
const FloatingHotbar=lazy(()=>import('./components/Hotbar.jsx').then(m=>({default:m.FloatingHotbar})));
function BootReport(){
 useEffect(()=>{
  const report=()=>{try{(window as any).pywebview?.api?.gui_health?.('RENDER_MOUNTED');}catch{}};
  report();window.addEventListener('pywebviewready',report,{once:true});
  return()=>window.removeEventListener('pywebviewready',report);
 },[]);
 return <MasterShell/>;
}
function App(){
 if(new URLSearchParams(window.location.search).get('hotbar')==='1')return <GuiRecoveryBoundary scope="hotbar"><Suspense fallback={null}><FloatingHotbar/></Suspense></GuiRecoveryBoundary>;
 return <GuiRecoveryBoundary scope="root"><Suspense fallback={<div role="status" style={{padding:24,color:'#edf3fa',background:'#192232'}}>Carregando interface BRAINNET…</div>}><BootReport/></Suspense></GuiRecoveryBoundary>;
}
export default App;
