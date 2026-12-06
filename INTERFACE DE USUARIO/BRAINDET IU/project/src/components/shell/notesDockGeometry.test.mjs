import test from 'node:test';
import assert from 'node:assert/strict';
import {notesDockWidth} from './notesDockGeometry.mjs';
test('relative dock width with offset',()=>assert.equal(notesDockWidth({width:1000,right:1200},800),40));
test('limits keep both notes and conversation visible',()=>{assert.equal(notesDockWidth({width:1000,right:1200},0),60);assert.equal(notesDockWidth({width:1000,right:1200},1200),28);});
test('invalid geometry preserves current width',()=>assert.equal(notesDockWidth({width:0,right:100},50,42),42));
