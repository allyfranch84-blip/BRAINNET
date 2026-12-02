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
