// ZIP files with what the browser brings along.
const u16 = (d, p) => d.getUint16(p, true), u32 = (d, p) => d.getUint32(p, true), utf = new TextDecoder(), raw = new TextEncoder();
const through = async (bytes, stream) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());

export async function unzip(bytes, want = () => true) {
  const d = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), out = new Map(); let e = bytes.length - 22;
  while (e >= 0 && u32(d, e) !== 0x06054b50) e--;
  if (e < 0) throw new Error('this is not a ZIP archive');
  let total = 0;
  for (let n = u16(d, e + 10), p = u32(d, e + 16); n > 0; n--) {
    if (u32(d, p) !== 0x02014b50) throw new Error('the archive is damaged');
    const how = u16(d, p + 10), size = u32(d, p + 20), real = u32(d, p + 24), a = u16(d, p + 28), at = u32(d, p + 42), name = utf.decode(bytes.subarray(p + 46, p + 46 + a));
    p += 46 + a + u16(d, p + 30) + u16(d, p + 32);
    if (!want(name)) continue;
    if ((total += real) > 5e8) throw new Error('the archive is too large');
    const from = at + 30 + u16(d, at + 26) + u16(d, at + 28), part = bytes.subarray(from, from + size);
    if (how !== 0 && how !== 8) throw new Error(`${name} is packed in a way that is not read`);
    out.set(name, how ? await through(part, new DecompressionStream('deflate-raw')) : part);
  }
  return out;
}
const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
const crc = b => { let c = ~0; for (const x of b) c = TABLE[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
export async function zip(files) {
  const parts = [], dir = []; let at = 0;
  for (const [name, data] of files) {
    const b = typeof data === 'string' ? raw.encode(data) : data, z = await through(b, new CompressionStream('deflate-raw')), n = raw.encode(name), head = (sig, extra) => { const h = new DataView(new ArrayBuffer(extra)); h.setUint32(0, sig, true); return h; };
    const common = (h, p) => { [20, 0x800, 8, 0, 0x21].forEach((v, i) => h.setUint16(p + 2 * i, v, true)); [crc(b), z.length, b.length].forEach((v, i) => h.setUint32(p + 10 + 4 * i, v, true)); h.setUint16(p + 22, n.length, true); };
    const local = head(0x04034b50, 30), entry = head(0x02014b50, 46); common(local, 4); entry.setUint16(4, 20, true); common(entry, 6); entry.setUint32(42, at, true);
    parts.push(local.buffer, n, z); dir.push(entry.buffer, n); at += 30 + n.length + z.length;
  }
  const size = dir.reduce((s, x) => s + x.byteLength, 0), end = new DataView(new ArrayBuffer(22)); end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true); end.setUint32(12, size, true); end.setUint32(16, at, true);
  return new Uint8Array(await new Blob([...parts, ...dir, end.buffer]).arrayBuffer());
}
