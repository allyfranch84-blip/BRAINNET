import test from 'node:test';
import assert from 'node:assert/strict';
import {sceneToSvg} from './sceneExport.mjs';

const scene={version:1,type:'scene',title:'A & B',shapes:[
 ['rect',10,20,30,40,'blue'],['ellipse',20,40,30,40,'green'],
 ['line',1,2,3,4,'red'],['arrow',1,2,3,4,'teal'],
 ['curve',1,2,3,4,5,6,'gray'],['text',100,100,'<script>&"\'','ink',14]
]};
const svg=sceneToSvg(scene);
for(const [name,expected] of [
 ['rect','x="10" y="20" width="30" height="40"'],
 ['ellipse','cx="35" cy="60" rx="15" ry="20"'],
 ['arrow','marker-end="url(#bn-teal)"'],
 ['curve','M1 2 Q3 4 5 6'],
 ['escaped label','&lt;script&gt;&amp;&quot;&apos;'],
 ['escaped title','<title>A &amp; B</title>']
])test(name,()=>assert.ok(svg.includes(expected)));
test('deterministic standalone SVG',()=>{
 assert.equal(sceneToSvg(scene),svg);
 assert.ok(svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg"'));
 assert.ok(svg.endsWith('</svg>'));
 assert.ok(!svg.includes('<script>'));
});
for(const [name,patch] of [
 ['invalid coordinates',{shapes:[['line',0,0,1001,1,'blue']]}],
 ['injected color',{shapes:[['rect',10,20,30,40,'blue" onload="x']]}],
 ['unsupported type',{type:'diagram'}],
 ['invalid primitive',{shapes:[['script',1,2,3,4,'blue']]}]
])test(name,()=>assert.throws(()=>sceneToSvg({...scene,...patch}),/INVALID_SCENE_EXPORT/));
