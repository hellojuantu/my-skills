import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const cache = path.join(scriptDir, '..', '.cache', 'console');
const upstream = process.env.CONSOLE_UPSTREAM || 'http://mini:8111';
const port = Number(process.env.CONSOLE_PROXY_PORT || 8122);
const cookieFile = process.env.CONSOLE_COOKIE || path.join(process.env.HOME, '.config/cloudcanal/slot01.cookie');
const seedDir = process.env.CONSOLE_SEED || '/tmp/cc-doc-shot';

function readToken() {
  const text = fs.readFileSync(cookieFile, 'utf8');
  const line = text.split('\n').find((item) => item.startsWith('jwt_token='));
  if (!line) throw new Error(`jwt_token line missing in ${cookieFile}`);
  return line.slice('jwt_token='.length).trim();
}

function seedCopy(pathname) {
  const base = path.basename(pathname);
  const candidates = [
    path.join(seedDir, base),
    path.join(seedDir, 'index.html'),
    path.join(seedDir, 'index.js'),
    path.join(seedDir, 'vendors.js'),
  ];
  if (pathname === '/' || pathname === '/index.html') {
    const html = path.join(seedDir, 'index.html');
    return fs.existsSync(html) ? html : '';
  }
  const named = candidates.find((file) => path.basename(file) === base && fs.existsSync(file));
  if (named) return named;
  if (base.startsWith('index.') && fs.existsSync(path.join(seedDir, 'index.js'))) return path.join(seedDir, 'index.js');
  if (base.startsWith('chunk-vendors.') && fs.existsSync(path.join(seedDir, 'vendors.js'))) return path.join(seedDir, 'vendors.js');
  return '';
}

async function save(url, dest) {
  const seeded = seedCopy(url);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  if (seeded && fs.existsSync(seeded) && path.resolve(seeded) !== path.resolve(dest)) {
    fs.copyFileSync(seeded, dest);
    return;
  }
  const response = await fetch(upstream + url);
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  fs.writeFileSync(dest, Buffer.from(await response.arrayBuffer()));
}

async function ensureCache() {
  fs.mkdirSync(cache, { recursive: true });
  const indexPath = path.join(cache, 'index.html');
  if (!fs.existsSync(indexPath)) await save('/', indexPath);
  const html = fs.readFileSync(indexPath, 'utf8');
  const refs = [...html.matchAll(/(?:src|href)="([^"]+)"/g)].map((match) => match[1].split('?')[0]);
  for (const ref of refs) {
    const pathname = ref.startsWith('./') ? `/${ref.slice(2)}` : ref;
    if (!pathname.startsWith('/') || !pathname.endsWith('.js')) continue;
    const dest = path.join(cache, pathname);
    if (!fs.existsSync(dest)) await save(pathname, dest);
  }
}

function cachedFile(pathname) {
  if (pathname === '/') return path.join(cache, 'index.html');
  const file = path.join(cache, pathname);
  return fs.existsSync(file) ? file : '';
}

const token = readToken();
await ensureCache();

const server = http.createServer((req, res) => {
  const url = new URL(req.url, `http://127.0.0.1:${port}`);
  const file = req.method === 'GET' ? cachedFile(url.pathname) : '';
  if (file) {
    const type = file.endsWith('.js') ? 'text/javascript' : 'text/html';
    const headers = { 'content-type': type, 'cache-control': 'no-cache' };
    if (type === 'text/html') headers['set-cookie'] = `jwt_token=${token}; Path=/`;
    res.writeHead(200, headers);
    fs.createReadStream(file).pipe(res);
    return;
  }
  const headers = { ...req.headers, host: new URL(upstream).host };
  const proxy = http.request(upstream + req.url, { method: req.method, headers }, (up) => {
    res.writeHead(up.statusCode || 502, up.headers);
    up.pipe(res);
  });
  proxy.on('error', (error) => {
    res.writeHead(502);
    res.end(error.message);
  });
  req.pipe(proxy);
});

server.listen(port, '127.0.0.1', () => {
  console.log(`proxy http://127.0.0.1:${port}`);
});
