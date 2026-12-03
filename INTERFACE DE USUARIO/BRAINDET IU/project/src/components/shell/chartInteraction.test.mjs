import test from 'node:test';
import assert from 'node:assert/strict';
import {pointIndex,interval,selectionStats,svgPoint} from './chartInteraction.mjs';
test('nearest index with endpoints, clipping and one point',()=>{
 assert.equal(pointIndex(65,7),0);assert.equal(pointIndex(675,7),6);
 assert.equal(pointIndex(370,7),3);assert.equal(pointIndex(-100,7),0);
 assert.equal(pointIndex(900,7),6);assert.equal(pointIndex(370,1),0);
 assert.equal(pointIndex(NaN,7),null);
});
test('reversed brush and missing endpoint',()=>{
 const rows=[{value:2},{value:null},{value:8},{value:null}];
 assert.deepEqual(interval(3,0,4),[0,3]);
 assert.deepEqual(selectionStats(rows,3,0),{range:[0,3],count:2,missing:2,min:2,max:8,mean:5,delta:null});
 assert.equal(selectionStats(rows,0,2).delta,6);
 assert.deepEqual(selectionStats(rows,1,1),{range:[1,1],count:0,missing:1,min:null,max:null,mean:null,delta:null});
 assert.equal(interval(-1,2,4),null);
});
test('screen to SVG uses inverse coordinate transform',()=>{
 const fake={getScreenCTM:()=>({inverse:()=>({})}),createSVGPoint:()=>({matrixTransform(){return {x:(this.x-10)/2,y:(this.y-20)/2};}})};
 assert.deepEqual(svgPoint(fake,140,64),{x:65,y:22});
 assert.equal(svgPoint({getScreenCTM:()=>null},0,0),null);
});
