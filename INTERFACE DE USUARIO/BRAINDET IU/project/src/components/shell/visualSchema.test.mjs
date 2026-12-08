import test from 'node:test';
import assert from 'node:assert/strict';
import {validVisual,desktopBounds} from './visualSchema.mjs';
test('numeric chart must be bounded and finite',()=>{
 const v={version:1,type:'bar_chart',title:'Dados',unit:'MB',data:[{label:'A',value:1}]};
 assert.equal(validVisual(v),true);
 assert.equal(validVisual({...v,data:[{label:'A',value:Infinity}]}),false);
 assert.equal(validVisual({...v,data:[{label:'A',value:-1}]}),false);
});
test('diagram edges reference known distinct nodes',()=>{
 const v={version:1,type:'diagram',title:'Fluxo',nodes:[{id:'a',label:'A'},{id:'b',label:'B'}],edges:[{from:'a',to:'b'}]};
 assert.equal(validVisual(v),true);
 assert.equal(validVisual({...v,edges:[{from:'a',to:'x'}]}),false);
});
test('desktop keeps negative positions',()=>{
 const v={version:1,type:'monitor_layout',title:'Desktop',monitors:[{label:'1',rect:[-1920,0,0,1080]},{label:'2',rect:[0,0,1600,900]}],windows:[]};
 assert.equal(validVisual(v),true);
 assert.deepEqual(desktopBounds(v.monitors),[-1920,0,3520,1080]);
 assert.equal(validVisual({...v,type:'html'}),false);
});

test('monitor map validates independent cursor positions',()=>{
 const v={version:1,type:'monitor_layout',title:'Desktop',monitors:[{label:'Monitor 3',rect:[-800,0,0,600]},{label:'Monitor 1',rect:[0,0,800,600]}],windows:[],cursors:[{id:'human_0',position:[-300,100],status:'OBSERVED'},{id:'agent_0',position:[300,100],status:'LAST_OBSERVED'}]};
 assert.equal(validVisual(v),true);
 assert.equal(validVisual({...v,cursors:[{...v.cursors[0],position:[900,900]}]}),false);
});


// K05a pixel maps are fixed-length hexadecimal data, never arbitrary CSS.
const k05map={version:1,type:'perceptual_map',title:'DISPLAY1',cols:2,rows:2,
 color:'000000'.repeat(4),contrast:'00'.repeat(4),edges:'00'.repeat(4),spectrum:'00'.repeat(576)};
if(!validVisual(k05map)||validVisual({...k05map,color:'url(#bad)'.repeat(3)})||validVisual({...k05map,cols:49}))throw Error('perceptual map validation');
