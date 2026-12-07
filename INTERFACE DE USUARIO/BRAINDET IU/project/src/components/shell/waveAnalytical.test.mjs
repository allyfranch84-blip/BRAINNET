import test from 'node:test';
import {DEFAULTS,valuesFor,axisFor,ticksFor,stepSegments} from './waveAnalytical.mjs';
import {realTerrain} from './waveFieldGeometry.mjs';
const check=(condition,msg)=>{if(!condition)throw Error(msg)};
test("default values match requested settings",()=>{check(DEFAULTS.surfaceOpacity===.95&&DEFAULTS.wireOpacity===.15&&DEFAULTS.quality==='high'&&DEFAULTS.smoothing===8&&DEFAULTS.gain===.5&&DEFAULTS.speed===1&&!DEFAULTS.autoOrbit&&DEFAULTS.projection==='3d'&&DEFAULTS.part==='real','defaults')});
test("activity gap and retained count zero stay distinct",()=>{const v=valuesFor({real:[0,2,0,1],firstBin:1},'activity','real');check(v[0]===null&&v[2]===0&&stepSegments(v).length===3&&stepSegments(v)[0].from===.25,'gaps')});
test("phase radians and magnitude use actual values",()=>{const c={real:[0,-1,3],imag:[1,0,4]};check(valuesFor(c,'fhrr','phase')[0]===Math.PI/2&&valuesFor(c,'fhrr','amplitude')[2]===5&&axisFor('fhrr','phase',[]).max===Math.PI,'phase')});
test("activity ticks are integers and fixed scale is honored",()=>{const a=axisFor('activity','real',[0,2,7]);check(a.min===0&&a.max===7&&ticksFor(a,'activity').every(Number.isInteger)&&axisFor('activity','real',[10],{fixed:true,fixedMax:3}).max===3,'scale')});
test("measured zero and percentages preserve meaning",()=>{const c={unit:'%',max:1,points:[{value:0},{value:.42}]};check(valuesFor(c,'signals','real')[1]===42&&axisFor('signals','real',[],{signal:c}).max===100&&valuesFor(c,'signals','real')[0]===0,'signals')});
test("real connected terrain anchors and no invented temporal oscillation",()=>{const a=realTerrain([{real:[0,2]},{real:[2,0]}],{nx:5,nz:3,gain:.5,commonScale:2});check(a[1]===0&&a[4*3+1]===.5&&a[(2*5)*3+1]===.5&&a[(2*5+4)*3+1]===0&&a[(5)*3+1]===.25&&a.every(Number.isFinite),'terrain')});

import {interpolateCounts} from './waveFieldGeometry.mjs';
test('smooth counts preserve bin centers and bounded range',()=>{const a=[0,4,0,2];check(a.every((v,i)=>interpolateCounts(a,(i+.5)/a.length,true)===v),'centers');check(Array.from({length:1001},(_,i)=>interpolateCounts(a,i/1000,true)).every(x=>x>=0&&x<=4),'range');});
test('flat inputs and raw steps stay exact',()=>{check(interpolateCounts([0,0,0],.37,true)===0&&interpolateCounts([2,2],.4,true)===2,'flat');check(interpolateCounts([0,4,0,2],.24,false)===0&&interpolateCounts([0,4,0,2],.25,false)===4&&interpolateCounts([0,4,0,2],.25,true)===2,'step');});
