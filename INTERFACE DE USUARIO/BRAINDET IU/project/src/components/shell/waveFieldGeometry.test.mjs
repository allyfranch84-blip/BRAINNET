import test from 'node:test';
import assert from 'node:assert/strict';
import {smoothSamples,interpolate,makeSurface,makeTopology} from './waveFieldGeometry.mjs';
function check(cond,message){if(!cond)throw Error(message)}
test("surface has XYZ and finite values",()=>{const v=makeSurface([1,0,-1],[0,1,0],{nx:17,nz:9});check(v.length===459&&v.every(Number.isFinite),"shape") });
test("depth really varies",()=>{const v=makeSurface([1,1],[0,0],{nx:3,nz:3,depth:2});check(v[2]===-1&&v[20]===1,"depth");check(v[1]!==v[10],"phase sweep") });
test("zero input has flat elevation",()=>{const v=makeSurface([0,0],[0,0],{nx:3,nz:3,baseY:2});check(v.filter((_,i)=>i%3===1).every(x=>x===2),"flat") });
test("index topology stays inside grid",()=>{const t=makeTopology(96,40);check(t.faces.length===95*39*6&&t.faces.every(i=>i<3840)&&t.lines.every(i=>i<3840),"indices") });
test("all four projections finite",()=>{for(const part of ['real','imag','amplitude','phase'])check(makeSurface([0,1,-1],[1,0,0],{part}).every(Number.isFinite),part) });

import {makeDemoTerrain} from './waveFieldGeometry.mjs';
import {normals as terrainNormals} from './waveFieldGeometry.mjs';
test('demo terrain joins channels on a single rectangular grid',()=>{
 const profiles=[{real:[-1,-1],imag:[0,0]},{real:[0,0],imag:[0,0]},{real:[1,1],imag:[0,0]}];
 const p=makeDemoTerrain(profiles,{nx:5,nz:9,smooth:0,gain:1,depth:4});
 assert.equal(p.length,135);assert.equal(p[1],-1);assert.equal(p[(4*5)*3+1],0);assert.equal(p[(8*5)*3+1],1);
 assert.ok(p.every(Number.isFinite));assert.ok(terrainNormals(p,5,9).every(Number.isFinite));
});

test('demo terrain interpolates between original profiles',()=>{
 const profiles=[{real:[-1,-1],imag:[0,0]},{real:[0,0],imag:[0,0]},{real:[1,1],imag:[0,0]}];
 const p=makeDemoTerrain(profiles,{nx:5,nz:9,smooth:0,gain:1,depth:4});
 assert.ok(p[16]>p[1]&&p[16]<p[61]&&p[76]>p[61]&&p[76]<p[121]);
 for(const part of ['real','imag','amplitude','phase'])for(const [nx,nz] of [[56,33],[96,65],[128,97]])assert.ok(makeDemoTerrain(profiles,{nx,nz,part}).every(Number.isFinite));
});
