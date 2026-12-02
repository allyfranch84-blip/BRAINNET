import test from 'node:test';
import assert from 'node:assert/strict';
import {validVisual} from './visualSchema.mjs';
test('scene valid with geometry and text',()=>{
 const v={version:1,type:'scene',title:'Cena',shapes:[['rect',1,1,100,100,'blue'],['text',50,50,'Olá','ink',20]]};
 assert.equal(validVisual(v),true);
 assert.equal(validVisual({...v,shapes:[['rect',0,0,2000,20,'red']]}),false);
 assert.equal(validVisual({...v,shapes:[['image',0,0,100,100,'https://example.org']]}),false);
});
