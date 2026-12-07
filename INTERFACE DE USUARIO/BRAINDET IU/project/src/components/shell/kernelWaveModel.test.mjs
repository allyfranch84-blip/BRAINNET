import test from 'node:test';
import {catalog,buildActivity} from './kernelWaveModel.mjs';
import {normals} from './waveFieldGeometry.mjs';
const check=(v,msg)=>{if(!v)throw Error(msg)};
test("event bins preserve counts and identity",()=>{const a=buildActivity({temporal:{history:{visual_roi:[{age_ms:20,status:'CHANGED'},{age_ms:499,status:'STABLE'},{age_ms:500,status:'BASELINE'}]}}},catalog);check(a.length===1&&a[0].group==='vision'&&a[0].real[59]===2&&a[0].real[58]===1&&a[0].peaks[0].states.CHANGED===1,'bin');});
test("missing and expired data never generate a wave",()=>{check(buildActivity({temporal:{history:{microphone:[{age_ms:30000,status:'CAPTURED'}]}}},catalog).length===0,'missing');});
test("timeline provenance is separate",()=>{const a=buildActivity({timeline:{events:[{group:'reasoning',kind:'model_selected',age_ms:10}]}},catalog);check(a[0].source==='bridge_events'&&a[0].group==='reasoning','provenance');});
test("smooth normals for a plane are vertical",()=>{const n=normals(new Float32Array([0,0,0,1,0,0,0,0,1,1,0,1]),2,2);check(n.every((x,i)=>Math.abs(x-(i%3===1?1:0))<1e-6),'normal');});
test("sloping surface normals unit length",()=>{const n=normals(new Float32Array([0,0,0,1,1,0,0,0,1,1,1,1]),2,2);check(Math.abs(Math.hypot(...n.slice(0,3))-1)<1e-6&&n[0]<0,'normal');});

import {projectPoint} from './waveFieldGeometry.mjs';
test('marker projection center and positive X',()=>{const cam={yaw:0,pitch:0,zoom:1};const p=projectPoint(0,0,0,cam,1.65);check(p.x===50&&p.y===50&&projectPoint(1,0,0,cam,1.65).x>50,'projection');});
