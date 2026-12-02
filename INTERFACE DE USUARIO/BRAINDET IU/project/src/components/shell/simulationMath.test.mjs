import test from 'node:test';
import assert from 'node:assert/strict';
import {simulate} from './simulationMath.mjs';
import {validVisual} from './visualSchema.mjs';
test('compound exact model',()=>{assert.ok(Math.abs(simulate('compound',{principal:1000,rate:10,years:2}).metrics[0][1]-1210)<1e-8)});
test('ideal projectile',()=>{assert.ok(Math.abs(simulate('projectile',{speed:10,angle:45,gravity:10}).metrics[0][1]-10)<1e-8)});
test('workflow savings',()=>{assert.ok(Math.abs(simulate('workflow',{tasks:100,reuse:80,tokens:1000}).metrics[1][1]-20000)<1e-8)});
test('unknown model rejected',()=>{assert.equal(validVisual({version:1,type:'simulation',title:'X',model:'constructor',params:{}}),false)});
