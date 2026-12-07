import test from 'node:test';
import assert from 'node:assert/strict';
import {responsePremises,detailNodes,graphAdjacency} from '../src/components/shell/conceptGraphLayout.js';
const row={schema:'OC.map.1',status:'RECENT_RESPONSE_PREMISES',refs:[
 {scope:'chat-a',unit_id:'one',state:'RESPONSE_PREMISE'},
 {scope:'semantic-public',unit_id:'two',state:'RESPONSE_PREMISE'}]};
const e=(source,target,uid,scope,origin='document')=>({source,target,evidence_id:uid,chat_scope:scope,
 origin,status:'PROPOSED',event_kind:'SOURCE_STORED'});
test('only exact scope/unit on original relation, never label or derived link',()=>{
 const a=e('a','b','one','chat-a'),b=e('c','d','one','chat-b'),p=e('p','q','two',undefined,'public');
 const derived={...a,source:'x',status:'ANALOGY_CANDIDATE'};
 const wrong={...a,target:'y',event_kind:undefined};
 const sameLabel=e('z','w','different','chat-a');
 const r=responsePremises([a,b,p,derived,wrong,sameLabel],row);
 assert.deepEqual([...r.matches],[a,p]);assert.deepEqual([...r.nodes],['a','b','p','q']);
 assert.equal(r.found.size,2);
 assert.equal(responsePremises([a],{...row,status:'NO_RECENT_PREMISES'}).nodes.size,0);
 assert.equal(responsePremises([a],null).nodes.size,0);
});
test('premises take LOD priority without displacing selection',()=>{
 const nodes=Array.from({length:60},(_,i)=>({id:String(i)}));
 const adj=graphAdjacency(nodes,[]);
 const r=detailNodes(nodes,adj,.25,'59',new Set(['58','57']));
 assert.equal(r[0].id,'59');assert.ok(r.some(n=>n.id==='58')&&r.some(n=>n.id==='57'));
 assert.equal(nodes.length,60);
});
