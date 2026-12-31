// 真实试点版：全部内容都在这一个网页里，双击即可打开，不联网。
import { loadPyodide } from './pyodide.mjs';
const bytes = async k => { const e = document.getElementById('d-' + k), b = await (await fetch('data:application/octet-stream;base64,' + e.textContent)).blob(); e.remove(); return new Uint8Array(await new Response(b.stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()); }, text = async k => new TextDecoder().decode(await bytes(k)), url = (b, type) => URL.createObjectURL(new Blob([b], { type }));
globalThis.KEMAI = {
  file: async () => { throw Error('没有随附视频'); }, files: async () => JSON.parse(await text('app')), shim: () => text('shim'), page: async k => url(await bytes(k), 'text/html;charset=utf-8') + (k === 'teacher' ? '#/list?w=real' : ''),
  python: async () => {
    const wasm = await bytes('wasm'), make = (await import(url(await bytes('asm'), 'text/javascript'))).default, real = window.fetch.bind(window);
    window.fetch = (u, o) => String(u?.url || u).endsWith('pyodide.asm.wasm') ? Promise.resolve(new Response(wasm, { headers: { 'Content-Type': 'application/wasm' } })) : real(u, o);
    try { return await loadPyodide({ indexURL: 'https://local.invalid/', createPyodideModule: make, stdLibURL: url(await bytes('std')), lockFileContents: JSON.parse(await text('lock')) }); } finally { window.fetch = real; }
  },
};
import('./host.js');
