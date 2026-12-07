import test from 'node:test';
import assert from 'node:assert/strict';
import {buildActiveChannels} from './activeWaveModel.mjs';
const p={indices:[0,7],real:[.1,-.2],imag:[0,0],rms:.2};
const sample={active:{schema:'waves.active.v1',status:'EXPERIMENTAL',dimensions:8,sequence:1,channels:[{operation:'binding',sequence:1,age_ms:10,...p}],field:p}};
test('active sample preserves exact coordinates and composite',()=>{const v=buildActiveChannels(sample);assert.equal(v.length,2);assert.deepEqual(v[0].real,p.real);assert.equal(v[1].id,'active_total');});
test('no synthetic data for empty or malformed field',()=>{assert.deepEqual(buildActiveChannels({}),[]);assert.deepEqual(buildActiveChannels({active:{...sample.active,status:'EMPTY'}}),[]);assert.deepEqual(buildActiveChannels({active:{...sample.active,channels:[{...sample.active.channels[0],real:[NaN,0]}]}}),[]);});
test('decay updates revision without new operation',()=>{const next={active:{...sample.active,channels:[{...sample.active.channels[0],age_ms:20}]}};assert.notEqual(buildActiveChannels(sample)[1].revision,buildActiveChannels(next)[1].revision);});
