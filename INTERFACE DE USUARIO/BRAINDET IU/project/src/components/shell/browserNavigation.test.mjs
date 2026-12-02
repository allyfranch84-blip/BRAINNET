import test from 'node:test';
import assert from 'node:assert/strict';
import {addressTarget} from './browserNavigation.mjs';
test('domain gets HTTPS',()=>assert.equal(addressTarget('www.ibge.gov.br'),'https://www.ibge.gov.br/'));
test('explicit search',()=>assert.equal(addressTarget('economia brasileira'),'https://www.google.com/search?q=economia%20brasileira'));
test('dangerous schemes blocked',()=>assert.throws(()=>addressTarget('javascript:alert(1)')));
test('explicit url preserved',()=>assert.equal(addressTarget('https://pt.wikipedia.org/wiki/Brasil'),'https://pt.wikipedia.org/wiki/Brasil'));
