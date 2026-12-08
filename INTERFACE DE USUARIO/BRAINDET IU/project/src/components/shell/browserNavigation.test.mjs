import test from 'node:test';
import assert from 'node:assert/strict';
import {addressTarget} from './browserNavigation.mjs';
test('domain gets HTTPS',()=>assert.equal(addressTarget('www.ibge.gov.br'),'https://www.ibge.gov.br/'));
test('explicit search',()=>assert.equal(addressTarget('economia brasileira'),'https://www.google.com/search?q=economia%20brasileira'));
test('dangerous schemes blocked',()=>assert.throws(()=>addressTarget('javascript:alert(1)')));
test('explicit url preserved',()=>assert.equal(addressTarget('https://pt.wikipedia.org/wiki/Brasil'),'https://pt.wikipedia.org/wiki/Brasil'));


import {fixedSites,addRecentSite} from './browserNavigation.mjs';
test('five requested shortcuts only',()=>assert.deepEqual(fixedSites.map(x=>x[0]),['Google','DuckDuckGo','Wikipédia','wikiHow','YouTube']));
test('recent origins deduplicate and omit page data',()=>{
 const first=addRecentSite([],'https://www.ibge.gov.br/private?q=secret#id');
 assert.deepEqual(first,[{label:'ibge.gov.br',url:'https://www.ibge.gov.br/'}]);
 assert.equal(addRecentSite(first,'https://www.ibge.gov.br/other').length,1);
 assert.equal(addRecentSite(first,'file:///C:/secret'),first);
});
test('fixed shortcut resolves by accented name',()=>assert.equal(addressTarget('wikipédia'),'https://pt.wikipedia.org/'));

test('chat search uses a literal query or opens Google in a fresh tab',async()=>{const {chatSearchTarget}=await import('./browserNavigation.mjs');assert.equal(chatSearchTarget(''),'https://www.google.com/');assert.equal(chatSearchTarget('a & b'),'https://www.google.com/search?q=a%20%26%20b');assert.equal(chatSearchTarget('https://example.org/'),'https://www.google.com/search?q=https%3A%2F%2Fexample.org%2F');assert.throws(()=>chatSearchTarget('/editor'));});

import {createReceiptFence} from './browserNavigation.mjs';
test('stale status cannot replace a more recent command receipt',()=>{
 const fence=createReceiptFence();
 const poll=fence.issue(),command=fence.issue();
 assert.equal(fence.current(poll),false);assert.equal(fence.current(command),true);
 const next=fence.issue();assert.equal(fence.current(command),false);assert.equal(fence.current(next),true);
});
test('view cleanup invalidates all outstanding requests and tabs have independent fences',()=>{
 const a=createReceiptFence(),b=createReceiptFence();
 const old=a.issue(),other=b.issue();a.invalidate();
 assert.equal(a.current(old),false);assert.equal(b.current(other),true);
 const now=a.issue();assert.equal(a.current(now),true);assert.equal(a.current(old),false);
});
