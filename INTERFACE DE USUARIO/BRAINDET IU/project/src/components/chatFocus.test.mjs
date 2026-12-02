import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const source=readFileSync(new URL('./MasterShell_(1).jsx',import.meta.url),'utf8');
const component=name=>{
  const start=source.indexOf('function '+name+'(');
  assert.ok(start>=0);
  const next=source.indexOf('\nfunction ',start+1);
  return source.slice(start,next<0?undefined:next);
};
test('home Omnibar does not reference the chat-only compact flag',()=>{
  const home=component('Omnibar');
  assert.match(home,/useChatInputFocus\(messages, pending\)/);
  assert.doesNotMatch(home,/\bcompact\b/);
});
test('ChatPanel disables input autofocus only in browser dock',()=>{
  const chat=component('ChatPanel');
  assert.match(chat,/compact=false/);
  assert.match(chat,/useChatInputFocus\(messages, pending, !compact\)/);
});
