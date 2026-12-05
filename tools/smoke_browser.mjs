#!/usr/bin/env node
/**
 * Browser smoke test for PiPER-Digital-Twin.
 * Launches Chrome with a temporary profile, checks autoplay/model/boxes/q motion,
 * captures a screenshot, and writes outputs/browser_validation.json.
 *
 * Run with the project server already running on 8766:
 *   node tools/smoke_browser.mjs
 */
import fs from 'node:fs';
import { spawn } from 'node:child_process';
import path from 'node:path';
import os from 'node:os';

const CHROME_CANDIDATES = process.platform === 'win32' ? [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe') : '',
] : [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
];
const CHROME = process.env.CHROME_BIN || CHROME_CANDIDATES.find(p => p && fs.existsSync(p)) || CHROME_CANDIDATES[0];
const URL = process.env.ROBOT_TWIN_URL || 'http://127.0.0.1:8766/view3d.html';
const PORT = Number(process.env.CDP_PORT || 9226);
const PROFILE = path.join(os.tmpdir(), `piper-digital-twin-smoke-${process.pid}`);
const chrome = spawn(CHROME, [
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${PROFILE}`,
  '--no-first-run', '--no-default-browser-check', '--window-size=1440,1000',
  URL,
], { stdio: 'ignore' });

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function getPages() {
  for (let i = 0; i < 50; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json`);
      if (res.ok) return await res.json();
    } catch (_) {}
    await sleep(300);
  }
  throw new Error('Chrome DevTools endpoint not ready');
}

const pages = await getPages();
const page = pages.find(p => p.type === 'page' && p.url.includes('view3d'));
if (!page) throw new Error('view3d page not found');
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map(); const exceptions = [];
ws.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') {
    exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  }
};
const send = (method, params = {}) => new Promise(res => {
  const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params }));
});
await new Promise(r => ws.onopen = r);
await send('Runtime.enable'); await send('Page.enable'); await send('DOM.enable');
await sleep(5000);
const evalJs = async expr => (await send('Runtime.evaluate', { expression: expr, returnByValue: true })).result?.result?.value;
const first = await evalJs(`JSON.stringify({
  status: document.getElementById('modelStatus')?.textContent,
  q: document.getElementById('qReadout')?.textContent,
  t: document.getElementById('video')?.currentTime,
  paused: document.getElementById('video')?.paused,
  ready: document.getElementById('video')?.readyState,
  overlay: [document.getElementById('trackOverlay')?.width, document.getElementById('trackOverlay')?.height],
  syncView: document.getElementById('syncView')?.checked,
  statusClass: document.getElementById('modelStatus')?.className
})`);
await sleep(1400);
const second = await evalJs(`JSON.stringify({
  q: document.getElementById('qReadout')?.textContent,
  t: document.getElementById('video')?.currentTime,
  paused: document.getElementById('video')?.paused
})`);
const a = JSON.parse(first), b = JSON.parse(second);
const checks = [
  ['model loaded', /PiPER/.test(a.status || '')],
  ['video ready', (a.ready || 0) >= 3],
  ['video not paused (muted autoplay)', a.paused === false],
  ['video advances or loops', Number(b.t) !== Number(a.t)],
  ['boxes canvas sized', a.overlay?.[0] > 0 && a.overlay?.[1] > 0],
  ['view sync default on', a.syncView === true],
  ['status moved to corner', a.statusClass === 'scene-status'],
  ['q has six labels', /J1=.*J6=/.test(a.q || '')],
  ['q changes over time', a.q !== b.q],
  ['no runtime exceptions', exceptions.length === 0],
];
const shot = await send('Page.captureScreenshot', { format: 'png' });
fs.writeFileSync('docs/browser_smoke.png', Buffer.from(shot.result.data, 'base64'));
// Switch to the second video preset and verify the video/track/model rebind.
await send('Runtime.evaluate', { expression: `const s=document.getElementById('presetSelect'); s.value='left3'; s.dispatchEvent(new Event('change'));` });
await sleep(2600);
const third = JSON.parse(await evalJs(`JSON.stringify({
  src: document.getElementById('video')?.src.split('/').pop(),
  w: document.getElementById('video')?.videoWidth,
  h: document.getElementById('video')?.videoHeight,
  q: document.getElementById('qReadout')?.textContent,
  paused: document.getElementById('video')?.paused
})`));
checks.push(['preset left3 bound', third.src === 'piper_left3.mp4']);
checks.push(['preset left3 dimensions', third.w === 720 && third.h === 672]);
checks.push(['preset left3 q', /J1=.*J6=/.test(third.q || '')]);
checks.push(['preset left3 autoplay', third.paused === false]);
checks.push(['no runtime exceptions after switch', exceptions.length === 0]);
const shot2 = await send('Page.captureScreenshot', { format: 'png' });
fs.writeFileSync('docs/preset_left3.png', Buffer.from(shot2.result.data, 'base64'));
// Upload a known clip through the browser file input and verify the job/auto-load flow.
const doc = await send('DOM.getDocument', { depth: -1 });
const input = await send('DOM.querySelector', { nodeId: doc.result.root.nodeId, selector: '#uploadVideo' });
if (input.result?.nodeId) {
  await send('DOM.setFileInputFiles', {
    nodeId: input.result.nodeId,
    files: [path.resolve('datasets/piper_videos/piper_view.mp4')],
  });
  await sleep(4500);
}
const uploaded = JSON.parse(await evalJs(`JSON.stringify({
  job: document.getElementById('jobStatus')?.textContent,
  src: document.getElementById('video')?.src.split('/').pop(),
  options: [...document.getElementById('presetSelect')?.options || []].filter(o => o.value).map(o => o.textContent),
  selected: document.getElementById('presetSelect')?.value
})`));
checks.push(['upload analysis completed', /解析完成/.test(uploaded.job || '')]);
checks.push(['upload auto-loaded video', uploaded.src === 'piper_view.mp4']);
checks.push(['upload not added to default list', uploaded.options.length === 16 && uploaded.selected === '']);
const shot3 = await send('Page.captureScreenshot', { format: 'png' });
fs.writeFileSync('docs/upload_smoke.png', Buffer.from(shot3.result.data, 'base64'));
// Verify every registered library entry loads (16 total, excluding the upload entry).
const ids = JSON.parse(await evalJs(`JSON.stringify([...document.getElementById('presetSelect').options].map(o=>o.value).filter(v=>v && !v.startsWith('upload-')))`));
const bad = [];
for (const id of ids) {
  await send('Runtime.evaluate', { expression: `const s=document.getElementById('presetSelect'); s.value=${JSON.stringify(id)}; s.dispatchEvent(new Event('change'));` });
  await sleep(420);
  const row = JSON.parse(await evalJs(`JSON.stringify({w:document.getElementById('video').videoWidth,h:document.getElementById('video').videoHeight,ready:document.getElementById('video').readyState,q:document.getElementById('qReadout').textContent})`));
  if (!row.w || row.ready < 2 || !/J1=.*J6=/.test(row.q)) bad.push(id);
}
checks.push(['all 16 library entries load', ids.length === 16 && bad.length === 0]);
const shot4 = await send('Page.captureScreenshot', { format: 'png' });
fs.writeFileSync('docs/library_16.png', Buffer.from(shot4.result.data, 'base64'));
const ok = checks.every(c => c[1]);
const report = {
  ok, url: URL, checks: checks.map(([name, pass]) => ({ name, pass })),
  first: a, second: b, third, exceptions,
  screenshot: 'docs/browser_smoke.png',
  preset_screenshot: 'docs/preset_left3.png',
  upload: uploaded,
  upload_screenshot: 'docs/upload_smoke.png',
  library: {count: ids.length, bad},
};
fs.writeFileSync('outputs/browser_validation.json', JSON.stringify(report, null, 2));
console.log(JSON.stringify({ ok, checks: report.checks, exceptions }, null, 2));
ws.close();
chrome.kill('SIGTERM');
await sleep(500);
process.exit(ok ? 0 : 1);
