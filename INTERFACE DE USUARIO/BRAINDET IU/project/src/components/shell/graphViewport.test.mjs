import test from 'node:test';
import assert from 'node:assert/strict';
import {timestamp,temporalIndex,temporalSlice,projectPoint,chooseLabels} from './graphViewport.mjs';
test('pitch, yaw and roll are independent rotations',()=>{
 const p=[70,40,15],base=projectPoint(p);
 for(const k of ['yaw','pitch','roll'])assert.notDeepEqual(projectPoint(p,{[k]:.7}),base);
 assert.deepEqual(projectPoint(p,{flat:true,yaw:2,pitch:1,roll:1}),projectPoint(p,{flat:true}));
 const q=projectPoint(p,{pan:[23,-12]});assert.equal(q[0]-base[0],23);assert.equal(q[1]-base[1],-12);
});
test('timeline never invents time, excludes future edges and optional unknowns',()=>{
 const data={nodes:[{id:'a'},{id:'b'},{id:'c'},{id:'d'}],edges:[{source:'a',target:'b',recorded_at:1700000000},{source:'b',target:'c',recorded_at:1700000001},{source:'a',target:'d'}]};
 const ix=temporalIndex(data);
 assert.equal(ix.steps.length,2);assert.equal(timestamp(undefined),null);
 assert.deepEqual(temporalSlice(data.nodes,data.edges,ix,ix.steps[0],false).nodes.map(n=>n.id),['a','b']);
 assert.equal(temporalSlice(data.nodes,data.edges,ix,ix.steps[0],false).edges.length,1);
 assert.deepEqual(temporalSlice(data.nodes,data.edges,ix,ix.steps[0],true).nodes.map(n=>n.id),['a','b','d']);
});
test('labels obey collision constraints and selected priority',()=>{
 const items=Array.from({length:30},(_,i)=>({id:i,label:'conceito muito comprido '+i,point:[400,260],priority:i===0?1000:0,required:i===0}));
 const boxes=chooseLabels(items);assert.ok(boxes.has(0));assert.ok(boxes.size<30);
 const a=[...boxes.values()];for(let i=0;i<a.length;i++)for(let j=i+1;j<a.length;j++){const p=a[i],q=a[j];assert.ok(p.x+p.w<=q.x||q.x+q.w<=p.x||p.y+p.h<=q.y||q.y+q.h<=p.y);}
});
