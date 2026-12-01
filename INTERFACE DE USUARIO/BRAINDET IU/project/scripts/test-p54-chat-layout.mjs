import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const read = name => readFileSync(new URL('../src/components/'+name, import.meta.url),'utf8');
test('chat archive lives in sidebar and copy is in header',()=>{
  const shell=read('MasterShell_(1).jsx'), side=read('shell/WorkspaceShell.jsx');
  assert.match(side,/bn-sidebar-chats[\s\S]*?<ChatArchiveMenu/);
  assert.match(shell,/<header className="bn-chat-header">[\s\S]*?<CopyButton text=\{historyText\}/);
  assert.doesNotMatch(shell,/<ChatArchiveMenu/);
  assert.match(shell,/<WorkspaceSidebar[^>]*archive=\{archive\}/);
});
test('existing markdown renderer keeps raw HTML and remote images disabled',()=>{
  const rich=read('shell/RichText.jsx');
  assert.match(rich,/ReactMarkdown skipHtml/);
  assert.match(rich,/remarkGfm/);
  assert.match(rich,/img:\(\{alt\}\)=>\s*<span>/);
});
