import test from 'node:test';
import assert from 'node:assert/strict';
import {organicLayout,sphericalLayout} from '../src/components/shell/conceptGraphLayout.js';
import {readFileSync} from 'node:fs';
const fixture=n=>Array.from({length:n},(_,i)=>({id:'node-'+String(i).padStart(3,'0')}));
const distance=(a,b)=>Math.hypot(...a.map((v,k)=>v-b[k]));
test('isotropic sphere in all three axes, bounded radii',()=>{
 for(const n of [24,51,120]){
  const nodes=fixture(n),pts=[...sphericalLayout(nodes,[]).values()];
  const means=[0,1,2].map(k=>pts.reduce((s,p)=>s+p[k],0)/n);
  const variances=means.map((m,k)=>pts.reduce((s,p)=>s+(p[k]-m)**2,0)/n);
  assert.ok(Math.max(...variances)/Math.min(...variances)<1.3,JSON.stringify(variances));
  const radii=pts.map(p=>Math.hypot(...p));
  assert.ok(Math.max(...radii)/Math.min(...radii)<1.4);
  for(let k=0;k<3;k++)assert.ok(pts.some(p=>p[k]>0)&&pts.some(p=>p[k]<0));
 }
});
test('deterministic order, graph springs attract, distinct 2D',()=>{
 const nodes=fixture(51),edges=Array.from({length:10},(_,i)=>({source:nodes[i].id,target:nodes[i+20].id,status:'PROPOSED'}));
 const free=sphericalLayout(nodes,[]),linked=sphericalLayout(nodes,edges);
 assert.deepEqual(linked,sphericalLayout([...nodes].reverse(),edges));
 const mean=layout=>edges.reduce((s,e)=>s+distance(layout.get(e.source),layout.get(e.target)),0)/edges.length;
 assert.ok(mean(linked)<mean(free));
 assert.notDeepEqual(linked,organicLayout(nodes,edges));
 const rotated=sphericalLayout(nodes,edges,linked);
 assert.equal(rotated.size,nodes.length);
 for(const p of rotated.values())assert.ok(p.every(Number.isFinite));
});
test('empty and singleton safe',()=>{
 assert.equal(sphericalLayout([],[]).size,0);
 assert.ok([...sphericalLayout(fixture(1),[]).values()][0].every(Number.isFinite));
});
test('canvas has no grid and detailed panels are overlays',()=>{
 const jsx=readFileSync(new URL('../src/components/shell/KnowledgeGraph.jsx',import.meta.url),'utf8');
 const css=readFileSync(new URL('../src/components/shell/knowledge.css',import.meta.url),'utf8');
 assert.ok(!jsx.includes('spatial&&Array.from({length:9}'));
 assert.ok(css.includes('.bn-concept-map .bn-graph-stage{background-image:none'));
 assert.ok(css.includes('.bn-map-drawer{position:absolute;'));
 assert.ok(jsx.indexOf('className="bn-map-drawer"')>jsx.indexOf('</svg>'));
 assert.ok(jsx.includes("sphericalLayout(layout.nodes,layout.edges,previous,kind==='concept')"));
 assert.ok(jsx.includes('workspace_memory_maintenance'));
});
