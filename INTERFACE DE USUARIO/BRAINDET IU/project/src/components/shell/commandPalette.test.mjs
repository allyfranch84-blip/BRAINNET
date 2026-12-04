import test from 'node:test';
import assert from 'node:assert/strict';
import {paletteQuery,matchingCommands,insertion,shouldCompleteOnEnter,hasCommandPrefix} from './commandPalette.mjs';
const rows=[{command:'/visual montar',syntax:'/visual montar <objetivo>',description:'Composição visual',requires_arguments:true},{command:'/cognicao iniciar',description:'Aprendizado',category:'Cognição'},{command:'/checkup',description:'Diagnóstico'}];
test('slash and help open catalog',()=>{assert.equal(paletteQuery('/'),'');assert.equal(paletteQuery('/help'),'');assert.equal(paletteQuery('texto /'),null);assert.equal(matchingCommands(rows,'/').length,3);});
test('accent insensitive and multiword',()=>{assert.equal(matchingCommands(rows,'/cognição')[0].command,'/cognicao iniciar');assert.equal(matchingCommands(rows,'/visual montar')[0].command,'/visual montar');assert.equal(matchingCommands(rows,'/inexistente').length,0);});
test('selection only inserts command without placeholders',()=>{assert.equal(insertion(rows[0]),'/visual montar ');assert.equal(insertion(rows[1]),'/cognicao iniciar');});

test('search by description, category and synonyms',()=>{const items=[{command:'/cognicao iniciar',description:'Laboratório de premissas',category:'Aprendizado',keywords:'aprender estudar ensinar'}];assert.equal(matchingCommands(items,'/estudar').length,1);assert.equal(matchingCommands(items,'/aprendizado').length,1);assert.equal(matchingCommands(items,'/premissas').length,1);});

const modes=[{command:'/veiculo',syntax:'/veiculo'},{command:'/veiculo modo',syntax:'/veiculo modo <auto|llm|hibrido>',requires_arguments:true},{command:'/visual montar',requires_arguments:true},{command:'/pesquise',requires_arguments:true}];
test('Enter submits completed MOAC mode with literal arguments',()=>{
 for(const value of ['/veiculo modo auto','/veiculo modo hibrido','/veículo modo llm','/VEICULO  MODO auto','/veiculo modo','/veiculo modo auto ']){
  assert.equal(shouldCompleteOnEnter(modes,value),false,value);
  assert.equal(hasCommandPrefix(value,modes[1]),true,value);
 }
 assert.equal(insertion(modes[1],'/veiculo modo auto'),'/veiculo modo auto');
 assert.equal(insertion(modes[1],'/veículo modo híbrido'),'/veículo modo híbrido');
});
test('arguments are not stripped even when found in catalog descriptions',()=>{
 for(const value of ['/visual montar um círculo','/pesquise "RNA mensageiro"','/pesquise  texto com  espaços']){
  assert.equal(shouldCompleteOnEnter(modes,value),false);
  const row=modes.find(r=>hasCommandPrefix(value,r));
  assert.equal(insertion(row,value),value);
 }
});
test('incomplete command search still completes normally',()=>{
 assert.equal(shouldCompleteOnEnter(modes,'/vis'),true);
 assert.equal(shouldCompleteOnEnter(modes,'/pesq'),true);
 assert.equal(insertion(modes[2],'/vis'),'/visual montar ');
 assert.equal(hasCommandPrefix('/pesquisex',modes[3]),false);
});
