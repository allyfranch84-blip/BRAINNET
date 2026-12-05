import test from 'node:test';
import assert from 'node:assert/strict';

// Reproduce the PyWebView API wrapper's positional argument collection.
test('parameter arguments shadows the JavaScript arguments object',()=>{
 const bad=new Function('operation','arguments','return Array.prototype.slice.call(arguments);');
 assert.deepEqual(bad('list',{}),[]);
});
test('payload preserves the operation and object for editor and terminal',()=>{
 const fixed=new Function('operation','payload','return Array.prototype.slice.call(arguments);');
 assert.deepEqual(fixed('list',{}),['list',{}]);
 assert.deepEqual(fixed('open',{}),['open',{}]);
 assert.deepEqual(fixed('write',{session:'example',text:'Get-Location'}),['write',{session:'example',text:'Get-Location'}]);
});
