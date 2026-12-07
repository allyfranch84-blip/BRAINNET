import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from 'typescript';

for (const file of ['WaveViewer.jsx','WaveField3D.jsx']) {
 test(file + ' compiles as JSX without syntax errors', () => {
  const source = readFileSync(new URL(file, import.meta.url), 'utf8');
  const result = ts.transpileModule(source, {
   fileName: file,
   compilerOptions: {jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},
   reportDiagnostics: true,
  });
  const errors = result.diagnostics.filter(d => d.category === ts.DiagnosticCategory.Error);
  assert.deepEqual(errors.map(d => ts.flattenDiagnosticMessageText(d.messageText,'\n')), []);
 });
}
