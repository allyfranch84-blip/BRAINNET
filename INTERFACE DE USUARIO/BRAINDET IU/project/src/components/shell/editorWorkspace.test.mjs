import test from "node:test";
import assert from "node:assert/strict";
import {tokens,boundedLine,sourceLines,logBlocks,sourceLink} from "./editorWorkspace.mjs";
test("tokens preserve source and distinguish comments",()=>{const line='def f(x): # comment';assert.equal(tokens(line,"a.py").map(t=>t[1]).join(""),line);assert.equal(tokens(line,"a.py").at(-1)[0],"comment");});
test("line bounds and CRLF",()=>{assert.equal(boundedLine("9",8),null);assert.equal(boundedLine("8",8),8);assert.deepEqual(sourceLines("a\r\nb\r\n"),["a","b"]);});
test("structured JSON and invalid fragments preserve content",()=>{assert.deepEqual(logBlocks('ready\n{\n "level":"error"\n}\nend').map(x=>x.kind),["line","json","line"]);assert.equal(logBlocks('{\nnot json\nlast').length,3);});
test("traceback links are scoped to project root",()=>{assert.deepEqual(sourceLink('File "A:\\BRAINNET\\BRAIN\\a.py", line 9',"A:\\BRAINNET"),{path:"BRAIN/a.py",line:9});assert.equal(sourceLink('File "A:\\other\\a.py", line 9',"A:\\BRAINNET"),null);assert.equal(sourceLink("BRAIN/../x.py:3","A:\\BRAINNET"),null);});
