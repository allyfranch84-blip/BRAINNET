import test from 'node:test';
import assert from 'node:assert/strict';
import {dockDrag} from './dockGeometry.mjs';
test('divider tracks right hand width and collapse threshold',()=>{
 const b={right:1000,width:800};
 assert.deepEqual(dockDrag(b,688),{mode:'split',width:39});
 assert.deepEqual(dockDrag(b,980),{mode:'compact'});
 assert.deepEqual(dockDrag(b,300),{mode:'split',width:62});
});
