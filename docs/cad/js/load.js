// A gzipped file of the page, unpacked in the browser. Reports how far the download is.
export async function unpacked(url, report) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url.pathname.split('/').pop()} did not load (${r.status})`);
  const total = +r.headers.get('content-length') || 0, reader = r.body.getReader(), parts = [];
  let got = 0;
  for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); got += value.length; report?.(total ? got / total : 0); }
  const blob = new Blob(parts), head = new Uint8Array(await blob.slice(0, 2).arrayBuffer());
  // Some servers unpack .gz files on the way.
  if (head[0] !== 0x1f || head[1] !== 0x8b) return new Uint8Array(await blob.arrayBuffer());
  return new Uint8Array(await new Response(blob.stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
}
