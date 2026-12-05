import test from "node:test";
import assert from "node:assert/strict";
import {orderedIds,moveTile,validLayout} from "./homeLayout.mjs";
test("ordem salva preserva novos blocos e ignora ids removidos",()=>assert.deepEqual(orderedIds(["b","b","antigo"],["a","b","settings"]),["b","a","settings"]));
test("arrastar e soltar altera posição sem duplicar",()=>{assert.deepEqual(moveTile(["a","b","c"],"a","c"),["b","c","a"]);assert.deepEqual(moveTile(["a","b","c"],"c","a"),["c","a","b"]);});
test("ids inválidos não alteram ordem",()=>{const a=["a","b"];assert.equal(moveTile(a,"x","a"),a);assert.deepEqual(validLayout({system:["a","a",3],skills:[]}),{system:["a"],skills:[]});});
