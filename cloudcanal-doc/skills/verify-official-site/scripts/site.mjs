#!/usr/bin/env node
// Drive the local Docusaurus site. Run this from the official site repo root.
// State lives in ../.run and is removed by cleanup.
// Proof files written with --path stay under the repo root.
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = process.cwd();
const runDir = path.join(scriptDir, '..', '.run');
const statePath = path.join(runDir, 'state.json');
const chromeBin = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const brands = {
  clougence: {
    npmScript: 'start:clougence',
    readyText: 'CloudCanal-企业级数据同步',
    title: 'CloudCanal',
  },
  bladepipe: {
    npmScript: 'start',
    readyText: 'BladePipe',
    title: 'BladePipe',
  },
  clouddm: {
    npmScript: 'start:dm',
    readyText: 'CloudDM企业级数据管理工具',
    title: 'CloudDM',
  },
};

function requireSiteRepo() {
  const pkgPath = path.join(repoRoot, 'package.json');
  if (!fs.existsSync(pkgPath)) die(`Run from the official site repository. No package.json in ${repoRoot}`);
  const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'));
  if (!pkg.scripts || !pkg.scripts['start:clougence']) {
    die(`Run from the official site repository. ${repoRoot} has no start:clougence script.`);
  }
}

function die(message, code = 1) {
  console.error(message);
  process.exit(code);
}

function readState() {
  if (!fs.existsSync(statePath)) die(`No verification instance. Run: node ${path.relative(repoRoot, fileURLToPath(import.meta.url))} launch`);
  return JSON.parse(fs.readFileSync(statePath, 'utf8'));
}

function writeState(state) {
  fs.mkdirSync(runDir, { recursive: true });
  fs.writeFileSync(statePath, JSON.stringify(state, null, 2));
}

function alive(pid) {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function killGroup(pid) {
  if (!pid || !alive(pid)) return;
  try {
    process.kill(-pid, 'SIGTERM');
  } catch {
    try { process.kill(pid, 'SIGTERM'); } catch { /* already gone */ }
  }
}

function freePort(start) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once('error', () => resolve(freePort(start + 1)));
    server.listen(start, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function httpText(url) {
  const response = await fetch(url);
  return { status: response.status, body: await response.text() };
}

function listenerPid(port) {
  const result = spawnSync('lsof', ['-nP', `-iTCP:${port}`, '-sTCP:LISTEN', '-t'], { encoding: 'utf8' });
  return result.stdout.trim().split('\n').filter(Boolean);
}

async function launch(argv) {
  if (fs.existsSync(statePath)) {
    const existing = JSON.parse(fs.readFileSync(statePath, 'utf8'));
    if (alive(existing.pid)) die(`Instance already running at ${existing.baseUrl} pid ${existing.pid}. Run cleanup before launching another.`);
  }
  const brandName = flag(argv, '--brand') || 'clougence';
  const brand = brands[brandName];
  if (!brand) die(`Unknown brand ${brandName}. Use clougence, bladepipe, or clouddm.`);
  const built = argv.includes('--built');
  if (built && brandName !== 'clougence') die('--built requires the CloudCanal brand');
  if (built && !fs.existsSync(path.join(repoRoot, 'build', 'search-index.json'))) {
    die('Build the Chinese search index first: npm run build:clougence -- --locale zh');
  }
  const requested = Number(flag(argv, '--port') || 4173);
  const port = await freePort(requested);
  fs.mkdirSync(runDir, { recursive: true });
  const logPath = path.join(runDir, 'server.log');
  const logFd = fs.openSync(logPath, 'w');
  const args = built ? ['serve', '--', '--config', 'docusaurus.config.clougence.ts'] : [brand.npmScript, '--'];
  const child = spawn('npm', ['run', ...args, '--port', String(port), '--host', '127.0.0.1', '--no-open'], {
    cwd: repoRoot,
    detached: true,
    stdio: ['ignore', logFd, logFd],
    env: { ...process.env, BROWSER: 'none', ...(built && { SITE_BRAND: 'clougence' }) },
  });
  child.unref();
  fs.closeSync(logFd);
  const state = {
    brand: brandName,
    port,
    pid: child.pid,
    baseUrl: `http://127.0.0.1:${port}`,
    logPath,
    chromePid: null,
    chromePort: null,
    pageId: null,
    startedAt: new Date().toISOString(),
  };
  writeState(state);
  const logReady = built
    ? log => /Serving .* directory at:/i.test(log)
    : log => /Docusaurus website is running at/i.test(log) && /compiled successfully/i.test(log);
  const deadline = Date.now() + 180000;
  let ready = false;
  while (Date.now() < deadline) {
    if (!alive(child.pid)) die(`Site server exited. See ${logPath}`);
    const log = fs.readFileSync(logPath, 'utf8');
    if (logReady(log)) {
      try {
        const page = await httpText(`${state.baseUrl}/`);
        if (page.status === 200 && page.body.includes(brand.readyText)) {
          ready = true;
          break;
        }
      } catch { /* still binding */ }
    }
    await sleep(1000);
  }
  if (!ready) die(`Server did not become usable within 180s. See ${logPath}`);
  console.log(JSON.stringify({ baseUrl: state.baseUrl, pid: state.pid, brand: brandName, readyText: brand.readyText }, null, 2));
}

async function doctor() {
  const state = readState();
  const brand = brands[state.brand];
  const pkg = JSON.parse(fs.readFileSync(path.join(repoRoot, 'package.json'), 'utf8'));
  const git = spawnSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: repoRoot, encoding: 'utf8' });
  const listeners = listenerPid(state.port);
  let status = 0;
  let hasReadyText = false;
  let error = '';
  try {
    const page = await httpText(`${state.baseUrl}/`);
    status = page.status;
    hasReadyText = page.body.includes(brand.readyText);
  } catch (err) {
    error = String(err);
  }
  const report = {
    baseUrl: state.baseUrl,
    brand: state.brand,
    pid: state.pid,
    pidAlive: alive(state.pid),
    listenerPids: listeners,
    listenerIsOurs: listeners.includes(String(state.pid)) || listeners.some((pid) => isDescendant(state.pid, Number(pid))),
    httpStatus: status,
    hasReadyText,
    docusaurus: pkg.dependencies['@docusaurus/core'],
    gitHead: git.stdout.trim(),
    error,
  };
  console.log(JSON.stringify(report, null, 2));
  if (!report.pidAlive || report.httpStatus !== 200 || !report.hasReadyText || !report.listenerIsOurs) process.exit(1);
}

function isDescendant(ancestor, pid) {
  const result = spawnSync('ps', ['-o', 'ppid=', '-p', String(pid)], { encoding: 'utf8' });
  const ppid = Number(result.stdout.trim());
  if (!ppid) return false;
  if (ppid === ancestor) return true;
  if (ppid === 1) return false;
  return isDescendant(ancestor, ppid);
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.next = 1;
    this.pending = new Map();
    this.waiters = [];
    ws.addEventListener('message', (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this.pending.has(message.id)) {
        const { resolve, reject } = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(JSON.stringify(message.error)));
        else resolve(message.result);
      } else if (message.method) {
        this.waiters = this.waiters.filter((waiter) => {
          if (waiter.method !== message.method) return true;
          waiter.resolve(message.params);
          return false;
        });
      }
    });
  }

  send(method, params = {}) {
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  waitFor(method, timeoutMs) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`Timed out waiting for ${method}`)), timeoutMs);
      this.waiters.push({
        method,
        resolve: (params) => {
          clearTimeout(timer);
          resolve(params);
        },
      });
    });
  }
}

async function openSocket(url) {
  const ws = new WebSocket(url);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', () => reject(new Error(`WebSocket failed ${url}`)), { once: true });
  });
  return new Cdp(ws);
}

async function ensureChrome(state) {
  if (state.chromePid && alive(state.chromePid) && state.chromePort) return state;
  if (!fs.existsSync(chromeBin)) die(`Chrome not found at ${chromeBin}`);
  const profile = path.join(runDir, 'chrome-profile');
  fs.rmSync(profile, { recursive: true, force: true });
  fs.mkdirSync(profile, { recursive: true });
  const chromeLog = fs.openSync(path.join(runDir, 'chrome.log'), 'w');
  const child = spawn(chromeBin, [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--no-default-browser-check',
    '--user-data-dir=' + profile,
    '--remote-debugging-port=0',
    '--window-size=1440,900',
  ], { detached: true, stdio: ['ignore', chromeLog, chromeLog] });
  child.unref();
  fs.closeSync(chromeLog);
  const logPath = path.join(runDir, 'chrome.log');
  const deadline = Date.now() + 15000;
  let chromePort = 0;
  while (Date.now() < deadline) {
    const log = fs.existsSync(logPath) ? fs.readFileSync(logPath, 'utf8') : '';
    const match = log.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/);
    if (match) {
      chromePort = Number(match[1]);
      break;
    }
    if (!alive(child.pid)) die(`Chrome exited. See ${logPath}`);
    await sleep(200);
  }
  if (!chromePort) die('Chrome did not expose a DevTools port');
  state.chromePid = child.pid;
  state.chromePort = chromePort;
  state.pageId = null;
  writeState(state);
  return state;
}

async function pageSocket(state) {
  await ensureChrome(state);
  const listUrl = `http://127.0.0.1:${state.chromePort}/json/list`;
  let list = await (await fetch(listUrl)).json();
  let page = list.find((target) => target.type === 'page' && target.id === state.pageId);
  if (!page) {
    const created = await fetch(`http://127.0.0.1:${state.chromePort}/json/new?about:blank`, { method: 'PUT' });
    page = await created.json();
    state.pageId = page.id;
    writeState(state);
  }
  const cdp = await openSocket(page.webSocketDebuggerUrl);
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  return cdp;
}

async function evaluate(cdp, expression) {
  const result = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) die(JSON.stringify(result.exceptionDetails));
  return result.result?.value;
}

async function navigate(cdp, url) {
  const loaded = cdp.waitFor('Page.loadEventFired', 30000);
  await cdp.send('Page.navigate', { url });
  await loaded;
  await sleep(300);
}

function flag(argv, name) {
  const index = argv.indexOf(name);
  if (index === -1) return '';
  return argv[index + 1] || '';
}

async function withPage(fn) {
  const state = readState();
  const cdp = await pageSocket(readState());
  try {
    return await fn(cdp, state);
  } finally {
    cdp.ws.close();
  }
}

function locatorExpression(mode, value) {
  return `(() => {
    const value = ${JSON.stringify(value)};
    const visible = (el) => {
      const rect = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
    };
    let el = null;
    if (${JSON.stringify(mode)} === 'selector') el = [...document.querySelectorAll(value)].find(visible);
    else {
      const nodes = [...document.querySelectorAll('a, button, [role="button"], summary, [data-menu-item]')];
      el = nodes.find((node) => visible(node) && (node.innerText || node.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim() === value);
    }
    if (!el || !visible(el)) return { ok: false };
    el.scrollIntoView({ block: 'center', inline: 'center' });
    const rect = el.getBoundingClientRect();
    return { ok: true, x: rect.x + rect.width / 2, y: rect.y + rect.height / 2, text: (el.innerText || '').trim().slice(0, 200) };
  })()`;
}

async function pointAt(cdp, mode, value) {
  const point = await evaluate(cdp, locatorExpression(mode, value));
  if (!point?.ok) return point;
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 2, y: 2 });
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: point.x, y: point.y });
  return point;
}

async function commandOpen(argv) {
  const target = argv[0];
  if (!target) die('open requires a path or URL');
  await withPage(async (cdp, state) => {
    const url = target.startsWith('http') ? target : state.baseUrl + (target.startsWith('/') ? target : `/${target}`);
    await navigate(cdp, url);
    const landed = await evaluate(cdp, 'location.href');
    console.log(landed);
  });
}

async function commandClick(argv) {
  const selector = flag(argv, '--selector');
  const text = flag(argv, '--text');
  if (!selector && !text) die('click requires --text or --selector');
  await withPage(async (cdp) => {
    const point = await pointAt(cdp, selector ? 'selector' : 'text', selector || text);
    if (!point?.ok) {
      console.log(JSON.stringify(point));
      process.exit(1);
    }
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: point.x, y: point.y, button: 'left', clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: point.x, y: point.y, button: 'left', clickCount: 1 });
    await sleep(400);
    console.log(JSON.stringify(point));
  });
}

async function commandHover(argv) {
  const selector = flag(argv, '--selector');
  if (!selector) die('hover requires --selector');
  await withPage(async (cdp) => {
    const point = await pointAt(cdp, 'selector', selector);
    console.log(JSON.stringify(point));
    if (!point?.ok) process.exit(1);
    await sleep(400);
  });
}

async function commandFill(argv) {
  const selector = flag(argv, '--selector');
  const value = flag(argv, '--value');
  if (!selector) die('fill requires --selector');
  await withPage(async (cdp) => {
    const result = await evaluate(cdp, `(() => {
      const el = [...document.querySelectorAll(${JSON.stringify(selector)})].find(node => node.checkVisibility({ visibilityProperty: true }));
      if (!el) return { ok: false };
      el.focus();
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return { ok: true, value: el.value };
    })()`);
    console.log(JSON.stringify(result));
    if (!result?.ok) process.exit(1);
  });
}

async function commandPress(argv) {
  const key = argv[0];
  if (!key) die('press requires a key such as Enter');
  await withPage(async (cdp) => {
    // Chrome needs a carriage return to emit the keypress React handles on Enter.
    const event = { key, code: key, windowsVirtualKeyCode: key === 'Enter' ? 13 : 0 };
    await cdp.send('Input.dispatchKeyEvent', { ...event, type: 'keyDown', text: key === 'Enter' ? '\r' : '' });
    await cdp.send('Input.dispatchKeyEvent', { ...event, type: 'keyUp' });
    console.log(JSON.stringify({ ok: true, key }));
  });
}

async function commandText() {
  await withPage(async (cdp) => {
    const text = await evaluate(cdp, 'document.body.innerText');
    process.stdout.write(text);
  });
}

async function commandUrl() {
  await withPage(async (cdp) => {
    console.log(await evaluate(cdp, 'location.href'));
  });
}

async function commandWait(argv) {
  const expected = flag(argv, '--text');
  const timeoutMs = Number(flag(argv, '--timeout-ms') || 20000);
  const selector = flag(argv, '--selector');
  if (!expected && !selector) die('wait requires --text or --selector');
  const condition = selector
    ? `[...document.querySelectorAll(${JSON.stringify(selector)})].some(el =>
        el.checkVisibility({ visibilityProperty: true }) && el.innerText.includes(${JSON.stringify(expected || '')}))`
    : `document.body.innerText.includes(${JSON.stringify(expected)})`;
  await withPage(async (cdp) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (await evaluate(cdp, condition)) {
        console.log(JSON.stringify({ ok: true, text: expected, selector }));
        return;
      }
      await sleep(400);
    }
    die(`Timed out waiting for ${selector || "page text"} ${expected || ""}`);
  });
}

async function commandSnapshot(argv) {
  const out = flag(argv, '--path');
  if (!out) die('snapshot requires --path');
  await withPage(async (cdp, state) => {
    const data = await evaluate(cdp, `(() => ({
      url: location.href,
      title: document.title,
      h1: [...document.querySelectorAll('h1')].map((node) => node.innerText.trim()),
      links: [...document.querySelectorAll('a')].map((node) => (node.innerText || '').trim()).filter(Boolean).slice(0, 80)
    }))()`);
    data.brand = state.brand;
    data.baseUrl = state.baseUrl;
    const file = path.resolve(repoRoot, out);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(data, null, 2));
    console.log(file);
  });
}

async function commandScreenshot(argv) {
  const out = flag(argv, '--path');
  if (!out) die('screenshot requires --path');
  await withPage(async (cdp) => {
    const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
    const file = path.resolve(repoRoot, out);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, Buffer.from(shot.data, 'base64'));
    console.log(file);
  });
}

async function commandLongshot(argv) {
  const target = argv.find((arg) => arg && !arg.startsWith('--'));
  const out = flag(argv, '--path');
  if (!target || !out) die('longshot requires a site path and --path');
  await withPage(async (cdp, state) => {
    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1680, height: 1050, deviceScaleFactor: 1, mobile: false });
    const url = target.startsWith('http') ? target : state.baseUrl + (target.startsWith('/') ? target : `/${target}`);
    await cdp.send('Page.addScriptToEvaluateOnNewDocument', {
      source: `document.addEventListener('DOMContentLoaded', () => {
        const style = document.createElement('style');
        style.textContent = '.navbar, .theme-announcement-bar { display: none !important; }';
        document.documentElement.appendChild(style);
      });`,
    });
    await navigate(cdp, url);
    await evaluate(cdp, `(() => {
      const root = document.querySelector('.theme-doc-markdown');
      if (!root) return;
      for (const img of root.querySelectorAll('img')) img.loading = 'eager';
      const imgs = [...root.querySelectorAll('img')];
      let index = 0;
      const step = () => {
        if (index >= imgs.length) return;
        imgs[index].scrollIntoView();
        index += 1;
        setTimeout(step, 200);
      };
      step();
    })()`);
    const deadline = Date.now() + 60000;
    let info = null;
    while (Date.now() < deadline) {
      info = await evaluate(cdp, `(() => {
        const art = document.querySelector('.theme-doc-markdown');
        if (!art) return { ready: false, title: document.title };
        const imgs = [...art.querySelectorAll('img')];
        const rect = art.getBoundingClientRect();
        return {
          ready: imgs.length > 0 && imgs.every((img) => img.complete && img.naturalWidth > 0),
          imgs: imgs.length,
          loaded: imgs.filter((img) => img.complete && img.naturalWidth > 0).length,
          x: Math.max(0, Math.floor(rect.left + window.scrollX)),
          y: Math.max(0, Math.floor(rect.top + window.scrollY)),
          w: Math.ceil(rect.width),
          h: Math.ceil(Math.max(art.scrollHeight, rect.height)),
          title: document.title,
        };
      })()`);
      if (info?.ready) break;
      await sleep(500);
    }
    if (!info?.ready) die(`Article images did not load: ${JSON.stringify(info)}`);
    const shot = await cdp.send('Page.captureScreenshot', {
      format: 'png',
      captureBeyondViewport: true,
      clip: { x: info.x, y: info.y, width: info.w, height: info.h, scale: 1 },
    });
    const file = path.resolve(out.startsWith('/') ? out : path.join(repoRoot, out));
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, Buffer.from(shot.data, 'base64'));
    console.log(JSON.stringify({ file, title: info.title, imgs: info.imgs, width: info.w, height: info.h }));
  });
}

function cleanup() {
  if (!fs.existsSync(statePath)) {
    console.log(JSON.stringify({ removed: false }));
    return;
  }
  const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));
  killGroup(state.chromePid);
  killGroup(state.pid);
  const deadline = Date.now() + 8000;
  while (Date.now() < deadline && (alive(state.pid) || alive(state.chromePid))) {
    spawnSync('sleep', ['0.2']);
  }
  if (alive(state.pid)) {
    try { process.kill(-state.pid, 'SIGKILL'); } catch { /* gone */ }
  }
  if (alive(state.chromePid)) {
    try { process.kill(-state.chromePid, 'SIGKILL'); } catch { /* gone */ }
  }
  fs.rmSync(runDir, { recursive: true, force: true });
  console.log(JSON.stringify({ removed: true, baseUrl: state.baseUrl, pid: state.pid }));
}

const [action, ...argv] = process.argv.slice(2);
const actions = {
  launch,
  doctor,
  open: commandOpen,
  click: commandClick,
  hover: commandHover,
  fill: commandFill,
  press: commandPress,
  text: commandText,
  url: commandUrl,
  wait: commandWait,
  snapshot: commandSnapshot,
  screenshot: commandScreenshot,
  longshot: commandLongshot,
  cleanup,
};
if (!actions[action]) die('Use launch, doctor, open, hover, click, fill, press, text, url, wait, snapshot, screenshot, longshot, or cleanup');
if (action !== 'cleanup') requireSiteRepo();
await actions[action](argv);
