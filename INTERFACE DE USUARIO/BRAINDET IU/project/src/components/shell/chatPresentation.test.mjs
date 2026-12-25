import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {nearChatBottom,mayFollowChat,splitChatReceipt} from "./chatPresentation.mjs";
test("scroll stays detached as streaming grows until the user returns",()=>{
 assert.equal(nearChatBottom({scrollHeight:900,clientHeight:400,scrollTop:500}),true);
 assert.equal(nearChatBottom({scrollHeight:900,clientHeight:400,scrollTop:200}),false);
 for(let n=900;n<4000;n+=10)assert.equal(mayFollowChat(false),false);
 assert.equal(nearChatBottom({scrollHeight:4000,clientHeight:400,scrollTop:3570}),true);
 assert.equal(mayFollowChat(true),true);
});
test("receipt separated from copy/search/read response",()=>{
 assert.deepEqual(splitChatReceipt("Olá!"),{body:"Olá!",receipt:""});
 assert.deepEqual(splitChatReceipt("Olá!\n\n---\nMOAC.V2.1 · modo auto"),{body:"Olá!",receipt:"MOAC.V2.1 · modo auto"});
});
test("consumer wiring: no forced global scroll, reasoning before reply and branch only on AI",()=>{
 const shell=readFileSync(new URL("../MasterShell_(1).jsx",import.meta.url),"utf8");
 const chat=shell.slice(shell.indexOf("function ChatPanel("),shell.indexOf("function BrainStage("));
 assert.doesNotMatch(chat,/scrollIntoView/);
 assert.match(chat,/onScroll=\{onChatScroll\} onWheel=\{onChatWheel\}/);
 assert.match(chat,/mayFollowChat\(followRef.current\)/);
 assert.match(chat,/return <>\{details\}<RichText/);
 assert.match(chat,/m.role === "ai" && <MessageActions[^\n]*onFork=/);
 assert.match(chat,/MessageActions text=\{splitChatReceipt\(m.text\).body\}/);
 const actions=readFileSync(new URL("../ChatActions.jsx",import.meta.url),"utf8");
 assert.match(actions,/aria-label="Ler tudo"/);
 assert.match(actions,/aria-label="Pesquisar resposta"/);
 assert.match(actions,/aria-label="Ramificar daqui"/);
 assert.doesNotMatch(actions,/🔊|📋|🔍/);
});


test("send stays a disabled submit and stop is a distinct explicit control",()=>{
 const component=readFileSync(new URL("../SendStopButton.jsx",import.meta.url),"utf8");
 const shell=readFileSync(new URL("../MasterShell_(1).jsx",import.meta.url),"utf8");
 assert.match(component,/key="stop" type="button"/);
 assert.match(component,/key="send" type="submit" aria-label="Enviar"/);
 assert.match(component,/disabled=\{processing\|\|stopping\}/);
 assert.doesNotMatch(component,/type=\{processing/);
 assert.match(shell,/if\(!executionRef.current.processing\)return;/);
 assert.equal((shell.match(/<SendStopButton processing=\{pending\} canStop=\{canStop\}/g)||[]).length,2);
});


test("decider principal is visibly enabled only in the public conversation",()=>{
 const shell=readFileSync(new URL("../MasterShell_(1).jsx",import.meta.url),"utf8");
 assert.match(shell,/deciderSelection.scope===deciderScope&&deciderSelection.enabled/);
 assert.match(shell,/localStorage\.getItem\("bn\.decider\.public\."\+deciderScope\)/);
 assert.match(shell,/onSend\(deciderPublic&&!v.startsWith\('\/'\)\?"\/decider publico :: "\+v:v\)/);
 assert.match(shell,/aria-pressed=\{deciderPublic\}/);
 assert.match(shell,/Decider principal ativo nesta conversa pública/);
});
