// Dev server: the site with FAKE data in place of site/data.
// node tests/serve.mjs [--bare]   (--bare: no coordinates, 주차, school or commute yet)
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { make } from './fixtures/make.mjs';

const root = fileURLToPath(new URL('..', import.meta.url));
const data = join(root, 'tests/fixtures/data');
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };
make(data, { enriched: !process.argv.includes('--bare') });

const port = process.env.PORT ?? 8000;
createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname));
  const file = path.startsWith('/data/') ? join(data, path.slice(6)) : join(root, 'site', path === '/' ? 'index.html' : path);
  try {
    const body = await readFile(file);
    res.writeHead(200, { 'content-type': `${types[extname(file)] ?? 'application/octet-stream'}; charset=utf-8` }).end(body);
  } catch { res.writeHead(404).end(); }
}).listen(port, '127.0.0.1', () => console.log(`http://localhost:${port} (fake data)`));
