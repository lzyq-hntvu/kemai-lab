// 模拟练习版：各部分是同一目录下的独立文件。
import { loadPyodide } from './pyodide.mjs';
import { zip } from './zip.js';
const at = p => new URL(p, document.baseURI).href, text = p => fetch(at(p)).then(r => { if (!r.ok) throw Error(p + ' ' + r.status); return r.text(); });
globalThis.KEMAI = {
  file: p => fetch(at(p)).then(r => r.arrayBuffer()), files: async () => JSON.parse(await text('app.json')), shim: () => text('shim.txt'), page: k => at(`guide/${k}.html${k === 'teacher' ? '#/list?w=sim' : ''}`),
  python: async () => loadPyodide({ indexURL: at('./'), stdLibURL: URL.createObjectURL(new Blob([zip(JSON.parse(await text('stdlib.json')))])) }),
};
import('./host.js');
