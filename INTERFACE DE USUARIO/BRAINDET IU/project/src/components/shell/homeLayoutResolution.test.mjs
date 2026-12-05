import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
test("Windows: importação explícita do componente HomeLayout, não do utilitário .mjs",()=>{
 const source=readFileSync(new URL("../MasterShell_(1).jsx",import.meta.url),"utf8");
 assert.match(source,/from "\.\/shell\/HomeLayout\.jsx";/);
 assert.doesNotMatch(source,/from "\.\/shell\/HomeLayout";/);
});
