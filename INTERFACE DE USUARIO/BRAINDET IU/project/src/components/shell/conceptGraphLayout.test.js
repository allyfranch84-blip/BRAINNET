import test from 'node:test';
import assert from 'node:assert/strict';
import {organicLayout,allowedRelation,relationType,graphDomain,domainColor,RELATION_TYPES} from './conceptGraphLayout.js';
const enabled=Object.keys(RELATION_TYPES);
test('three modes filter actual edge types',()=>{
 const mention={status:'MENTION_CANDIDATE'},stored={status:'PROPOSED'},analogy={status:'ANALOGY_CANDIDATE'},hub={status:'SHARED_FACET_CANDIDATE'};
 assert.equal(relationType(hub),'abstract');
 assert.equal(allowedRelation(mention,'abstract',enabled),false);
 assert.equal(allowedRelation(stored,'direct',enabled),true);
 assert.equal(allowedRelation(analogy,'direct',enabled),false);
 assert.equal(allowedRelation(analogy,'integrated',enabled),true);
 assert.equal(allowedRelation(hub,'abstract',enabled),true);
 assert.equal(allowedRelation(mention,'integrated',enabled.filter(x=>x!=='mention')),false);
});
test('domains come from evidence metadata, not node name',()=>{
 assert.equal(graphDomain({label:'neurônio'}),'Sem domínio atribuído');
 assert.equal(graphDomain({domains:['biologia']}),'Biologia');
 assert.equal(graphDomain({domains:['biologia','computação']}),'Sem domínio atribuído');
 assert.equal(graphDomain({kind:'shared_facet_candidate'}),'Abstrações');
 assert.notEqual(domainColor('Biologia'),domainColor('Abstrações'));
});
test('global positions finite, repeatable and attracted by actual links',()=>{
 const nodes=Array.from({length:12},(_,i)=>({id:'n'+i}));
 const edges=Array.from({length:5},(_,i)=>({source:'n0',target:'n'+(i+1),status:'PROPOSED'}));
 const a=organicLayout(nodes,edges),b=organicLayout(nodes,edges);
 assert.deepEqual(a,b);
 assert.equal(a.size,12);
 for(const p of a.values())assert(p.every(Number.isFinite));
 const dist=(i,j)=>Math.hypot(a.get('n'+i)[0]-a.get('n'+j)[0],a.get('n'+i)[1]-a.get('n'+j)[1]);
 const connected=Array.from({length:5},(_,i)=>dist(0,i+1)).reduce((x,y)=>x+y)/5;
 const isolated=Array.from({length:6},(_,i)=>dist(0,i+6)).reduce((x,y)=>x+y)/6;
 assert(connected<isolated);
 assert.equal(organicLayout(nodes,edges,a).size,12);
});
