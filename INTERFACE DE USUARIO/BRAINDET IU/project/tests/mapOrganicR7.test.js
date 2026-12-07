import test from 'node:test';
import assert from 'node:assert/strict';
import {graphAdjacency,sharedAffinity,cellRadius,labelOpacity,detailNodes,fluidOffset,organicLayout,sphericalLayout} from '../src/components/shell/conceptGraphLayout.js';
import {readFileSync} from 'node:fs';
const fixture=n=>Array.from({length:n},(_,i)=>({id:'concept:'+String(i).padStart(3,'0')}));
const edge=(a,b)=>({source:a,target:b,status:'PROPOSED'});
const dist=(a,b,d)=>Math.hypot(...a.slice(0,d).map((v,k)=>v-b[k]));
test('degree is distinct neighbors, size grows, label opacity bounded',()=>{
 const nodes=fixture(4),[a,b,c,d]=nodes.map(n=>n.id);
 const adj=graphAdjacency(nodes,[edge(a,b),edge(b,a),edge(a,b),edge(a,c),edge(a,a),edge(a,'outside')]);
 assert.equal(adj.get(a).size,2);assert.equal(adj.get(b).size,1);assert.equal(adj.get(d).size,0);
 assert.ok(cellRadius(9)>cellRadius(2)&&cellRadius(2)>cellRadius(0));
 assert.ok(cellRadius(2,1,true)>cellRadius(2));
 assert.ok(labelOpacity(2,.5)<labelOpacity(2,2));
 assert.ok(labelOpacity(2,1)<labelOpacity(9,1));
 assert.equal(labelOpacity(0,.25,1,true),1);
 assert.ok(labelOpacity(500,8)<=.88);
});
test('zoom increases nested view budgets, selected and its neighbors prioritized',()=>{
 const nodes=fixture(60),ids=nodes.map(n=>n.id),edges=ids.slice(1,15).map(b=>edge(ids[0],b));
 const adj=graphAdjacency(nodes,edges),sel=ids[59];
 const small=detailNodes(nodes,adj,.25,sel),middle=detailNodes(nodes,adj,1,sel),large=detailNodes(nodes,adj,3,sel);
 assert.ok(small.length<middle.length&&middle.length<large.length);
 assert.equal(large.length,nodes.length);assert.equal(small[0].id,sel);
 assert.deepEqual(middle.slice(0,small.length),small);
 assert.ok(small.some(n=>n.id===ids[0]));
 assert.equal(nodes.length,60);
});
test('shared neighbors count once, stronger pulls, bounded affinity graph',()=>{
 const ids=fixture(10).map(n=>n.id),[a,b,c,d,...rest]=ids;
 const edges=[...rest.slice(0,4).flatMap(n=>[edge(a,n),edge(b,n)]),edge(c,rest[0]),edge(d,rest[0]),edge(a,rest[0])];
 const before=JSON.stringify(edges),rows=sharedAffinity(ids,edges);
 const ab=rows.find(x=>x.a===0&&x.b===1),cd=rows.find(x=>x.a===2&&x.b===3);
 assert.equal(ab.count,4);assert.equal(cd.count,1);
 assert.ok(ab.strength>cd.strength&&ab.target<cd.target);
 for(let i=0;i<ids.length;i++)assert.ok(rows.filter(x=>x.a===i||x.b===i).length<=6);
 assert.equal(JSON.stringify(edges),before);
});
test('real layouts use affinity and retain stable finite coordinates',()=>{
 const nodes=fixture(24),ids=nodes.map(n=>n.id);
 const edges=ids.slice(2,8).flatMap(n=>[edge(ids[0],n),edge(ids[1],n)]);
 for(const [layout,d] of [[organicLayout,2],[sphericalLayout,3]]){
   const baseline=layout(nodes,edges,new Map(),false),withAffinity=layout(nodes,edges,new Map(),true);
   const before=dist(baseline.get(ids[0]),baseline.get(ids[1]),d),after=dist(withAffinity.get(ids[0]),withAffinity.get(ids[1]),d);
   console.log('AFFINITY_DISTANCE',d,before,after);
   assert.ok(after<before, 'dimensions='+d+' baseline='+before+' affinity='+after);
   assert.equal(withAffinity.size,nodes.length);
   for(const p of withAffinity.values())assert.ok(p.every(Number.isFinite));
   assert.deepEqual(withAffinity,layout(nodes,edges,new Map(),true));
 }
});
test('organic drift deterministic, bounded and nonmutating',()=>{
 const p=fluidOffset('id',3,true);assert.deepEqual(p,fluidOffset('id',3,true));
 assert.notDeepEqual(p,fluidOffset('id',4,true));assert.notDeepEqual(p,fluidOffset('other',3,true));
 for(let t=0;t<100;t+=.7){const [x,y,z]=fluidOffset('id',t,true);assert.ok(Math.abs(x)<=4&&Math.abs(y)<=4&&Math.abs(z)<=2.4);}
 assert.equal(fluidOffset('id',3,false)[2],0);
});
test('renderer uses same coordinates for edges and nodes, motion opt-out',()=>{
 const jsx=readFileSync(new URL('../src/components/shell/KnowledgeGraph.jsx',import.meta.url),'utf8');
 assert.ok(jsx.includes('projectedById.get(e.source),b=projectedById.get(e.target)'));
 assert.ok(jsx.includes('ids.has(e.source)&&ids.has(e.target)'));
 assert.ok(jsx.includes('prefers-reduced-motion: reduce'));
 assert.ok(jsx.includes('window.clearInterval(timer)'));
 assert.ok(jsx.includes('Movimento celular'));
 assert.ok(jsx.includes('detailNodes(eligible.nodes,eligible.adj,zoom,selected,premises.nodes)'));
});
