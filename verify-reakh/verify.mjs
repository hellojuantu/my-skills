#!/usr/bin/env node
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { once } from 'node:events';
import { existsSync } from 'node:fs';
import fs from 'node:fs/promises';
import http from 'node:http';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const fixture = 'tests/fixtures/chat-virtual-scroll/mock-api.mjs';
const candidates = process.env.REAKH_WEB_ROOT
  ? [path.resolve(process.env.REAKH_WEB_ROOT)]
  : [process.cwd(), path.join(process.cwd(), 'reakh')];
const checkout = candidates.find((dir) => existsSync(path.join(dir, fixture)));
if (!checkout) throw new Error('Run from reakh or its workspace, or set REAKH_WEB_ROOT to the web checkout.');
const root = await fs.realpath(checkout);
const requireFromWeb = createRequire(path.join(root, 'package.json'));
const { chromium } = requireFromWeb('playwright');
const { createServer: createVite } = await import(pathToFileURL(requireFromWeb.resolve('vite')).href);
const { startMockApi } = await import(pathToFileURL(path.join(root, fixture)).href);

const shellArg = (value) => "'" + value.replaceAll("'", "'\\''") + "'";
const apiPrefix = '/reakh/console/api/v1/';
const editorSelector = '.chat-plain-text-editor[role="textbox"][contenteditable="true"]:visible';
const jsonFile = (file, value) => fs.writeFile(file, JSON.stringify(value, null, 2) + '\n');
const git = (...args) => execFileSync('git', args, { cwd: root, encoding: 'utf8' }).trim();

async function query(origin, endpoint, payload = {}) {
  const response = await fetch(origin + apiPrefix + endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(10000),
    redirect: 'error'
  });
  assert.equal(response.status, 200, endpoint);
  const body = await response.json();
  assert.equal(body.code, '1', endpoint + ' ' + body.msg);
  return body.data;
}

async function doctor(directory) {
  const instance = JSON.parse(await fs.readFile(path.resolve(root, directory, 'instance.json'), 'utf8'));
  assert.equal(instance.root, root, 'Different ReAkh checkout');
  assert.equal(instance.head, git('rev-parse', 'HEAD'), 'Checkout HEAD changed');
  const { origin } = instance;
  assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
  const shell = await fetch(origin + '/c/fixture-a', { signal: AbortSignal.timeout(10000), redirect: 'error' });
  assert.equal(shell.headers.get('x-reakh-verify-run'), instance.id, 'Port belongs to a different instance');
  assert.equal(shell.status, 200);
  assert.match(await shell.text(), /src="\/src\/main\.js"/);
  const user = await query(origin, 'user/query_login_user');
  assert.equal(user.id, 'fixture-user');
  const sessions = await query(origin, 'chat/list_session');
  assert.ok(['fixture-a', 'fixture-b'].every((id) => sessions.list.some((row) => row.sessionId === id)));
  const history = await query(origin, 'chat/list_history', { sessionId: 'fixture-a', pageSize: 8 });
  assert.ok(
    history.list.some((row) => row.historyId && row.message),
    'Missing readable chat history'
  );
  return { origin, head: instance.head, user: user.id, sessions: sessions.list.map((row) => row.sessionId) };
}

async function openSession(page, origin) {
  await page.goto(origin + '/c/fixture-a', { waitUntil: 'domcontentloaded' });
  await page.locator('[data-chat-message-id="fixture-a-ai-fixture-a-39"]').waitFor({ state: 'attached' });
  await page.locator(editorSelector).waitFor();
}

async function chatTurn({ page, origin, api, feature, shot, report, release }) {
  await openSession(page, origin);
  const message = 'ReAkh verification ' + report.id;
  await page.locator(editorSelector).fill(message);
  await shot('01-draft');
  await page.locator('.composer-submit-button:visible').click();
  const rows = page.locator('.chat-message-list');
  await rows.getByText('Stream answer 0', { exact: false }).first().waitFor();
  if (feature === 'resume') {
    await shot('02-streaming');
    const resumed = page.waitForRequest((req) => new URL(req.url()).pathname === apiPrefix + 'chat/resume_stream');
    await page.reload({ waitUntil: 'domcontentloaded' });
    const { runId, sessionId } = (await resumed).postDataJSON();
    assert.equal(sessionId, 'fixture-a');
    report.resumedRun = runId;
    release();
  }
  await rows.getByText('Stream answer 3', { exact: false }).first().waitFor();
  await page.getByRole('button', { name: '停止生成', exact: true }).waitFor({ state: 'hidden' });
  const terminal = page.waitForResponse((r) => new URL(r.url()).pathname === apiPrefix + 'chat/list_history');
  await page.reload({ waitUntil: 'domcontentloaded' });
  const history = (await (await terminal).json()).data.list;
  const matching = history.filter((row) => row.message === message);
  assert.equal(matching.length, 1, 'Reload must read exactly one stored turn');
  const [turn] = matching;
  assert.equal(turn.runStatus, 'COMPLETED');
  const chunks = ['Stream answer 0', 'Stream answer 1', 'Stream answer 2', 'Stream answer 3'];
  assert.deepEqual(turn.response.match(/Stream answer \d+/g), chunks);
  if (feature === 'resume') assert.equal(report.resumedRun, 'run-' + turn.historyId);
  assert.equal(api.state.requests.filter((req) => req.path === 'chat/stream').length, 1, 'Duplicate submission');
  const answer = page.locator('[data-chat-message-id="fixture-a-ai-' + turn.historyId + '"]');
  await answer.getByText('Stream answer 3', { exact: false }).first().waitFor();
  assert.deepEqual((await answer.innerText()).match(/Stream answer \d+/g), chunks);
  await rows.getByText(message, { exact: true }).first().waitFor();
  await shot('03-reloaded');
  report.stored = { sessionId: 'fixture-a', historyId: turn.historyId, message, status: turn.runStatus, chunks };
}

async function sessions({ page, origin, api, report, shot }) {
  await openSession(page, origin);
  const editor = page.locator(editorSelector);
  for (const [letter, previous] of [
    ['A', ''],
    ['B', ''],
    ['A', 'Draft A'],
    ['B', 'Draft B']
  ]) {
    const id = 'fixture-' + letter.toLowerCase();
    const button = page.getByRole('button', { name: 'Fixture ' + letter, exact: true });
    await button.click();
    await page.waitForURL(origin + '/c/' + id);
    await page.locator('[data-chat-message-id="' + id + '-ai-' + id + '-39"]').waitFor({ state: 'attached' });
    assert.equal(await button.getAttribute('aria-current'), 'page');
    await editor.waitFor();
    assert.equal(await editor.textContent(), previous);
    if (!previous) await editor.fill('Draft ' + letter);
    await shot((previous ? 'restored-' : 'typed-') + letter);
  }
  const reads = api.state.requests.filter((req) => req.path === 'chat/list_history').map((req) => req.payload.sessionId);
  assert.ok(reads.includes('fixture-a') && reads.includes('fixture-b'));
  assert.equal(api.state.requests.filter((req) => req.path === 'chat/stream').length, 0);
  report.restoredDrafts = { 'fixture-a': 'Draft A', 'fixture-b': 'Draft B' };
}

async function ideas({ page, origin, api, report, shot }) {
  const catalog = JSON.parse(await fs.readFile(path.join(root, 'ideas/manifest.json'), 'utf8'));
  const idea = catalog.ideas.find((item) => item.id === 12);
  assert.ok(idea, 'Expected the bundled to-do list idea (12)');
  await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
  await page.locator('[data-ideas-feed-start] button').click();
  await page.waitForURL(origin + '/ideas');
  await page.reload({ waitUntil: 'domcontentloaded' });
  const card = page.locator('[data-idea-id="12"]');
  await card.scrollIntoViewIfNeeded();
  await shot('01-catalog');
  const preview = page.waitForResponse((r) => new URL(r.url()).pathname === '/idea-assets/12/preview.html');
  await card.click();
  assert.equal((await preview).status(), 200);
  await page.locator('[data-idea-preview][data-status="ready"]').waitFor();
  await shot('02-preview');
  await page.getByRole('button', { name: '做同款', exact: true }).click();
  await page.waitForURL(origin + '/');
  const editor = page.locator(editorSelector);
  await editor.filter({ hasText: idea.prompt.trim().slice(0, 24) }).waitFor();
  const draft = await editor.evaluate((el) => Array.from(el.children, (p) => p.textContent).join('\n'));
  assert.ok(draft.startsWith(idea.prompt.trim()), 'Incomplete idea prompt');
  assert.ok(draft.includes(origin + '/idea-assets/12/preview.html'), 'Missing reference to the selected idea');
  assert.equal(api.state.requests.filter((req) => req.path === 'chat/stream').length, 0);
  await shot('03-prefilled');
  report.draft = { ideaId: idea.id, title: idea.title, characters: draft.length, sent: false };
}

const journeys = { send: chatTurn, sessions, resume: chatTurn, ideas };

async function run(feature) {
  process.chdir(root);
  const location = path.join(root, 'logs/verify-reakh');
  await fs.mkdir(location, { recursive: true });
  const directory = await fs.mkdtemp(path.join(location, feature + '-'));
  const save = (name, value) => jsonFile(path.join(directory, name), value);
  const scratch = await fs.mkdtemp(path.join(root, 'node_modules/.verify-reakh-'));
  const report = {
    id: randomUUID(),
    feature,
    boundary: 'local Console HTTP/SSE fixture',
    screenshots: [],
    pageErrors: [],
    blockedOrigins: [],
    serviceWorkers: []
  };
  const stop = new AbortController();
  let api, vite, web, browser, page, context, release;
  const interrupt = () => {
    stop.abort();
    void browser?.close().catch(() => {});
  };
  process.once('SIGINT', interrupt);
  process.once('SIGTERM', interrupt);
  console.log('Evidence ' + directory);
  try {
    api = await startMockApi();
    api.state.persistHistoryOnTerminal = true;
    api.state.chunkDelay = 50;
    if (feature === 'resume')
      api.state.responseChunkGates = [
        undefined,
        new Promise((resolve) => {
          release = resolve;
        })
      ];
    process.env.VITE_BACKEND_TARGET = api.origin;
    process.env.VITE_BUILD_REGION = 'domestic';
    process.env.VITE_VUE_DEVTOOLS = 'false';
    web = http.createServer();
    vite = await createVite({
      root,
      mode: 'dev',
      envDir: false,
      envPrefix: 'REAKH_VERIFY_PUBLIC_',
      cacheDir: scratch,
      logLevel: 'error',
      optimizeDeps: { entries: ['index.html'] },
      server: { middlewareMode: { server: web }, hmr: { server: web }, watch: null }
    });
    web.on('request', (req, res) => {
      res.setHeader('X-Reakh-Verify-Run', report.id);
      if (req.url.startsWith('/api/proxy-oss-')) {
        res.writeHead(403).end();
        return;
      }
      vite.middlewares(req, res);
    });
    web.listen(0, '127.0.0.1');
    await once(web, 'listening');
    const origin = 'http://127.0.0.1:' + web.address().port;
    await save('instance.json', {
      id: report.id,
      origin,
      apiOrigin: api.origin,
      root,
      head: git('rev-parse', 'HEAD'),
      workingTree: git(
        'status',
        '--short',
        '--',
        'src',
        'public',
        'build',
        'ideas',
        'index.html',
        'package.json',
        'package-lock.json',
        'vite.config.js'
      ),
      scratch
    });
    report.doctor = await doctor(directory);
    console.log('Ready ' + origin + '/c/fixture-a');
    if (feature === 'serve') {
      console.log('cd ' + shellArg(root) + ' && ' + shellArg(fileURLToPath(import.meta.url)) + ' doctor ' + shellArg(directory));
      if (!stop.signal.aborted) await once(stop.signal, 'abort');
      return;
    }
    browser = await chromium.launch({ channel: 'chrome', headless: true });
    stop.signal.throwIfAborted();
    context = await browser.newContext({ viewport: { width: 1360, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' });
    context.on('serviceworker', (worker) => report.serviceWorkers.push(worker.url()));
    await context.route('**/*', (route) => {
      const target = new URL(route.request().url());
      if (target.origin === origin) return route.continue();
      if (!report.blockedOrigins.includes(target.origin)) report.blockedOrigins.push(target.origin);
      return route.abort();
    });
    await context.tracing.start({ screenshots: true, snapshots: true });
    page = await context.newPage();
    page.setDefaultTimeout(45000);
    page.on('pageerror', (error) => report.pageErrors.push(error.message));
    const shot = async (name) => {
      await page.screenshot({ path: path.join(directory, name + '.png') });
      report.screenshots.push(name + '.png');
    };
    await journeys[feature]({ page, origin, api, feature, report, shot, release });
    assert.deepEqual(api.state.unexpected, [], 'Unimplemented Console endpoint');
    assert.deepEqual(report.pageErrors, [], 'Uncaught browser error');
    assert.deepEqual(report.serviceWorkers, [], 'A service worker handled traffic outside the recorded page path');
    await fs.writeFile(path.join(directory, 'result.aria.txt'), await page.locator('body').ariaSnapshot());
    report.passed = true;
  } catch (error) {
    report.passed = false;
    report.error = error.message;
    await page?.screenshot({ path: path.join(directory, 'failure.png'), timeout: 5000 }).catch(() => {});
    throw error;
  } finally {
    release?.();
    report.requests = api?.state.requests.map(({ path, payload }) => ({ path, sessionId: payload.sessionId, runId: payload.runId }));
    report.events = api?.state.streamEvents.map(({ path, event }) => ({ path, event }));
    const finishTrace = context && browser.isConnected() ? context.tracing.stop({ path: path.join(directory, 'trace.zip') }) : undefined;
    const [trace] = await Promise.allSettled([finishTrace]);
    api?.close();
    const closed = await Promise.allSettled([
      browser?.close(),
      vite?.close(),
      new Promise((resolve) => {
        if (!web?.listening) return resolve();
        web.closeAllConnections();
        web.close(resolve);
      })
    ]);
    await fs.rm(scratch, { recursive: true, force: true });
    const failure = [trace, ...closed].find((result) => result.status === 'rejected');
    if (failure) {
      report.passed = false;
      report.cleanupError = failure.reason.message;
    }
    await save('result.json', report);
    process.removeListener('SIGINT', interrupt);
    process.removeListener('SIGTERM', interrupt);
    if (failure) throw failure.reason;
  }
  const playwright = path.join(root, 'node_modules/.bin/playwright');
  console.log('PASS ' + feature + '\n' + shellArg(playwright) + ' show-trace ' + shellArg(path.join(directory, 'trace.zip')));
}

const [command, directory] = process.argv.slice(2);
if (command === 'doctor' && directory) console.log(JSON.stringify(await doctor(directory), null, 2));
else if (!directory && (command === 'serve' || Object.hasOwn(journeys, command))) await run(command);
else {
  console.error('Usage: verify.mjs send|sessions|resume|ideas|serve  OR  verify.mjs doctor RUN_DIRECTORY');
  process.exitCode = 2;
}
