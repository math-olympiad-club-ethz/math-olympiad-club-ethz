// Static file server for the tests: serves site/ as GitHub Pages would, 404.html for a wrong address.  { gzip: true }
// compresses text files for a client that asks for it (the lag test, perf.mjs).
import http from 'node:http';
import { createReadStream, existsSync, readFileSync, statSync } from 'node:fs';
import { extname, join, normalize } from 'node:path';
import { gzipSync } from 'node:zlib';

const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.gz': 'application/gzip', '.pdf': 'application/pdf', '.png': 'image/png', '.txt': 'text/plain', '.tex': 'text/plain', '.woff2': 'font/woff2', '.webp': 'image/webp',
  '.svg': 'image/svg+xml' };      // without its type a browser draws no .svg (the squared paper, the seal's hole)
const TEXT = new Set(['.html', '.js', '.mjs', '.css', '.json', '.txt', '.tex', '.svg']);

export function startServer(root, port = 0, { gzip = false } = {}) {
  const zipped = new Map();          // file -> its gzip, made once
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://x');
    let path = normalize(decodeURIComponent(url.pathname)).replace(/^(\.\.[/\\])+/, '');
    if (path.endsWith('/')) path += 'index.html';
    const file = join(root, path);
    let st;
    try { st = statSync(file); } catch (e) {
      const lost = join(root, '404.html');
      res.writeHead(404, { 'Content-Type': TYPES['.html'] });
      res.end(existsSync(lost) ? readFileSync(lost) : 'not found');
      return;
    }
    if (st.isDirectory()) { res.writeHead(301, { Location: url.pathname + '/' }); res.end(); return; }
    const head = { 'Content-Type': TYPES[extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store' };
    if (gzip && TEXT.has(extname(file)) && /\bgzip\b/.test(req.headers['accept-encoding'] || '')) {
      if (!zipped.has(file)) zipped.set(file, gzipSync(readFileSync(file)));
      const body = zipped.get(file);
      res.writeHead(200, { ...head, 'Content-Encoding': 'gzip', 'Content-Length': body.length, Vary: 'Accept-Encoding' });
      res.end(body);
      return;
    }
    res.writeHead(200, { ...head, 'Content-Length': st.size });
    createReadStream(file).pipe(res);
  });
  return new Promise(resolve => server.listen(port, '127.0.0.1', () => resolve({ port: server.address().port, close: () => new Promise(r => server.close(r)) })));
}
