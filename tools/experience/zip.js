// 把标准库的源文件装成 Python 认得的目录包（只存放，不压缩）。
const T = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n >>> 0; });
const crc = b => { let c = ~0; for (const x of b) c = T[(c ^ x) & 255] ^ c >>> 8; return ~c >>> 0; };
export function zip(files) {
  const E = new TextEncoder(), out = [], dir = []; let at = 0, n = 0;
  for (const [name, text] of Object.entries(files)) {
    const f = E.encode(name), b = E.encode(text), c = crc(b), head = new DataView(new ArrayBuffer(30)), d = new DataView(new ArrayBuffer(46));
    head.setUint32(0, 0x04034b50, true); head.setUint16(4, 20, true); head.setUint16(12, 33, true); head.setUint32(14, c, true); head.setUint32(18, b.length, true); head.setUint32(22, b.length, true); head.setUint16(26, f.length, true);
    d.setUint32(0, 0x02014b50, true); d.setUint16(4, 20, true); d.setUint16(6, 20, true); d.setUint16(14, 33, true); d.setUint32(16, c, true); d.setUint32(20, b.length, true); d.setUint32(24, b.length, true); d.setUint16(28, f.length, true); d.setUint32(42, at, true);
    out.push(new Uint8Array(head.buffer), f, b); dir.push(new Uint8Array(d.buffer), f); at += 30 + f.length + b.length; n++;
  }
  const size = dir.reduce((s, x) => s + x.length, 0), end = new DataView(new ArrayBuffer(22)); end.setUint32(0, 0x06054b50, true); end.setUint16(8, n, true); end.setUint16(10, n, true); end.setUint32(12, size, true); end.setUint32(16, at, true);
  const all = [...out, ...dir, new Uint8Array(end.buffer)], r = new Uint8Array(at + size + 22); let p = 0; for (const x of all) { r.set(x, p); p += x.length; } return r;
}
