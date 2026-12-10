import React from "react";
import {describeActivity} from "./cognitiveActivity.mjs";
import "./cognitiveActivity.css";
export default function CognitiveActivity({pending,stopping,taskId,events,stream,lite=false}){
 const state=describeActivity({pending,stopping,taskId,events,stream});
 return <div className="bn-cognitive-activity" data-state={state.id} data-lite={lite?"1":"0"}>
  <span className="bn-cognitive-orb" aria-hidden="true"><span className="bn-cognitive-membrane"/><span className="bn-cognitive-current"/><span className="bn-cognitive-orbit"/></span>
  <span className="bn-cognitive-copy" role="status" aria-live="polite" aria-atomic="true"><strong>{state.label}</strong><small>{state.detail}{stream?.gap?" · fluxo parcial":""}</small></span>
 </div>;
}
