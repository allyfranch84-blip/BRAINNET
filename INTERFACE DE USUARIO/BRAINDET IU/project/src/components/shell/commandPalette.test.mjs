import test from 'node:test';
import assert from 'node:assert/strict';
import {paletteQuery,matchingCommands,insertion} from './commandPalette.mjs';
const rows=[{command:'/visual montar',syntax:'/visual montar <objetivo>',description:'Composição visual',requires_arguments:true},{command:'/cognicao iniciar',description:'Aprendizado',category:'Cognição'},{command:'/checkup',description:'Diagnóstico'}];
test('slash and help open catalog',()=>{assert.equal(paletteQuery('/'),'');assert.equal(paletteQuery('/help'),'');assert.equal(paletteQuery('texto /'),null);assert.equal(matchingCommands(rows,'/').length,3);});
test('accent insensitive and multiword',()=>{assert.equal(matchingCommands(rows,'/cognição')[0].command,'/cognicao iniciar');assert.equal(matchingCommands(rows,'/visual montar')[0].command,'/visual montar');assert.equal(matchingCommands(rows,'/inexistente').length,0);});
test('selection only inserts command without placeholders',()=>{assert.equal(insertion(rows[0]),'/visual montar ');assert.equal(insertion(rows[1]),'/cognicao iniciar');});

test('search by description, category and synonyms',()=>{const items=[{command:'/cognicao iniciar',description:'Laboratório de premissas',category:'Aprendizado',keywords:'aprender estudar ensinar'}];assert.equal(matchingCommands(items,'/estudar').length,1);assert.equal(matchingCommands(items,'/aprendizado').length,1);assert.equal(matchingCommands(items,'/premissas').length,1);});
