#!/usr/bin/env node
/**
 * PiPER-Digital-Twin server.
 *
 *  - static files + HTTP Range for video
 *  - POST /api/upload         raw video body, creates an analysis job
 *  - GET  /api/jobs/:id       job status / result
 *  - GET  /api/health
 *
 * The analysis backend is replaceable: tools/analyze_video.py is the adapter.
 * Today it can resolve the two known source clips; a future PiPER keypoint
 * model writes the same job result schema and the frontend needs no change.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { spawn } = require('child_process');

const PORT = Number(process.env.PORT) || 8766;
const ROOT = __dirname;
const UPLOADS = path.join(ROOT, 'uploads');
const JOBS = path.join(ROOT, 'jobs');
const ANNOTATIONS = path.join(ROOT, 'annotations');
const PYTHON = process.env.PYTHON_BIN || (process.platform === 'win32' ? 'python' : 'python3');
fs.mkdirSync(UPLOADS, { recursive: true });
fs.mkdirSync(JOBS, { recursive: true });
fs.mkdirSync(ANNOTATIONS, { recursive: true });

const jobs = new Map();
const MIME = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8', '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml', '.mp4': 'video/mp4',
  '.webm': 'video/webm', '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json',
  '.urdf': 'application/xml; charset=utf-8', '.dae': 'model/vnd.collada+xml',
  '.stl': 'model/stl', '.woff2': 'font/woff2', '.ico': 'image/x-icon',
};

function sendJson(res, code, obj) {
  const body = JSON.stringify(obj, null, 2);
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(body);
}
function cleanName(name) {
  return path.basename(String(name || 'video.mp4')).replace(/[^\w.\-\u4e00-\u9fff]+/g, '_');
}
function jobDir(id) { return path.join(JOBS, id); }
function recordJob(job) {
  try {
    const line = JSON.stringify({
      id: job.id, filename: job.filename, status: job.status,
      message: job.message || '', updatedAt: job.updatedAt,
      entry: job.result?.entry ? {
        id: job.result.entry.id, label: job.result.entry.label,
        video: job.result.entry.video, track: job.result.entry.track,
      } : null,
    }) + '\n';
    fs.appendFileSync(path.join(JOBS, 'index.ndjson'), line, 'utf8');
  } catch (_) { /* non-fatal */ }
}
function jobResultPath(id) { return path.join(jobDir(id), 'result.json'); }

function runAnalyzer(job) {
  const dir = jobDir(job.id);
  fs.mkdirSync(dir, { recursive: true });
  const log = fs.createWriteStream(path.join(dir, 'analysis.log'));
  const child = spawn(PYTHON, [
    path.join(ROOT, 'tools/analyze_video.py'),
    '--video', job.uploadPath,
    '--job', job.id,
    '--job-dir', dir,
    '--library', path.join(ROOT, 'data/library.json'),
  ], { cwd: ROOT });
  child.stdout.pipe(log);
  child.stderr.pipe(log);
  child.on('error', err => {
    job.status = 'failed'; job.message = `analyzer spawn failed: ${err.message}`;
    job.updatedAt = new Date().toISOString();
  });
  child.on('close', code => {
    try {
      if (fs.existsSync(jobResultPath(job.id))) {
        const result = JSON.parse(fs.readFileSync(jobResultPath(job.id), 'utf8'));
        job.status = result.status || (code === 0 ? 'ready' : 'failed');
        job.result = result;
        job.message = result.message || '';
      } else {
        job.status = 'failed';
        job.message = `analyzer exited ${code} without result.json`;
      }
    } catch (err) {
      job.status = 'failed';
      job.message = `analyzer result parse failed: ${err.message}`;
    }
    job.updatedAt = new Date().toISOString();
    recordJob(job);
  });
}

function handleApi(req, res, url) {
  if (url.pathname === '/api/health') {
    sendJson(res, 200, { ok: true, jobs: jobs.size, python: PYTHON });
    return true;
  }
  if (url.pathname === '/api/seeds/batch' && req.method === 'POST') {
    const chunks = []; let size = 0; let tooLarge = false;
    req.on('data', c => {
      if (tooLarge) return;
      size += c.length;
      if (size > 10 * 1024 * 1024) { tooLarge = true; res.writeHead(413); res.end('too large'); req.destroy(); return; }
      chunks.push(c);
    });
    req.on('end', () => {
      if (tooLarge) return;
      try {
        const payload = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if (!Array.isArray(payload.videos) || payload.videos.length === 0) throw new Error('videos[] required');
        payload.savedAt = new Date().toISOString();
        const out = path.join(ANNOTATIONS, 'batch-seeds.json');
        fs.writeFileSync(out, JSON.stringify(payload, null, 2), 'utf8');
        sendJson(res, 200, { ok: true, path: '/annotations/batch-seeds.json', count: payload.videos.length });
      } catch (err) {
        sendJson(res, 400, { error: err.message });
      }
    });
    return true;
  }
  if (url.pathname === '/api/seeds/latest' && req.method === 'GET') {
    const p = path.join(ANNOTATIONS, 'batch-seeds.json');
    if (!fs.existsSync(p)) { sendJson(res, 404, { error: 'no batch seeds yet' }); return true; }
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    fs.createReadStream(p).pipe(res);
    return true;
  }
  if (url.pathname === '/api/upload' && req.method === 'POST') {
    const id = `job-${Date.now()}-${crypto.randomBytes(3).toString('hex')}`;
    let rawName = req.headers['x-filename'] || 'video.mp4';
    try { rawName = decodeURIComponent(rawName); } catch (_) {}
    const filename = cleanName(rawName);
    const uploadPath = path.join(UPLOADS, `${id}-${filename}`);
    const chunks = [];
    let size = 0;
    let aborted = false;
    req.on('data', chunk => {
      if (aborted) return;
      size += chunk.length;
      if (size > 600 * 1024 * 1024) {
        aborted = true;
        res.writeHead(413, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'video too large (max 600MB)' }));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (aborted) return;
      fs.writeFileSync(uploadPath, Buffer.concat(chunks));
      const job = {
        id, filename, uploadPath, status: 'analyzing',
        createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(),
      };
      jobs.set(id, job);
      recordJob(job);
      runAnalyzer(job);
      sendJson(res, 202, {
        id, status: job.status, filename,
        jobUrl: `/api/jobs/${id}`,
      });
    });
    return true;
  }
  const jobMatch = url.pathname.match(/^\/api\/jobs\/([A-Za-z0-9_-]+)$/);
  if (jobMatch && req.method === 'GET') {
    const job = jobs.get(jobMatch[1]);
    if (!job) { sendJson(res, 404, { error: 'job not found' }); return true; }
    const publicJob = {
      id: job.id, filename: job.filename, status: job.status,
      message: job.message || '', createdAt: job.createdAt, updatedAt: job.updatedAt,
      result: job.result || null,
    };
    sendJson(res, 200, publicJob);
    return true;
  }
  const trackMatch = url.pathname.match(/^\/api\/jobs\/([A-Za-z0-9_-]+)\/track$/);
  if (trackMatch && req.method === 'GET') {
    const p = path.join(jobDir(trackMatch[1]), 'track.json');
    if (!fs.existsSync(p)) { sendJson(res, 404, { error: 'track not ready' }); return true; }
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    fs.createReadStream(p).pipe(res);
    return true;
  }
  return false;
}

const server = http.createServer((req, res) => {
  let url;
  try { url = new URL(req.url, `http://${req.headers.host || 'localhost'}`); }
  catch (_) { res.writeHead(400); res.end('Bad Request'); return; }
  if (handleApi(req, res, url)) return;

  let requestPath;
  try { requestPath = decodeURIComponent(url.pathname); }
  catch (_) { res.writeHead(400); res.end('Bad Request'); return; }
  const relative = requestPath.replace(/^[/\\]+/, '');
  let filePath = path.resolve(ROOT, relative);
  if (filePath !== ROOT && !filePath.startsWith(ROOT + path.sep)) {
    res.writeHead(403); res.end('Forbidden'); return;
  }
  if (relative === '' || filePath === ROOT) filePath = path.join(ROOT, 'index.html');
  else if (filePath.endsWith('/')) filePath = path.join(filePath, 'index.html');
  if (!path.extname(filePath)) filePath += '.html';
  const ext = path.extname(filePath).toLowerCase();
  const mime = MIME[ext] || 'application/octet-stream';

  if (ext === '.mp4' || ext === '.webm' || ext === '.glb') {
    fs.stat(filePath, (err, stat) => {
      if (err || !stat.isFile()) { res.writeHead(404); res.end('Not Found'); return; }
      const range = req.headers.range;
      if (!range) {
        res.writeHead(200, { 'Content-Type': mime, 'Content-Length': stat.size, 'Accept-Ranges': 'bytes' });
        fs.createReadStream(filePath).pipe(res); return;
      }
      const match = /^bytes=(\d*)-(\d*)$/.exec(range);
      if (!match) { res.writeHead(416, { 'Content-Range': `bytes */${stat.size}` }); res.end(); return; }
      const start = match[1] ? Number(match[1]) : 0;
      const end = match[2] ? Math.min(Number(match[2]), stat.size - 1) : stat.size - 1;
      if (start > end || start >= stat.size) {
        res.writeHead(416, { 'Content-Range': `bytes */${stat.size}` }); res.end(); return;
      }
      res.writeHead(206, {
        'Content-Type': mime, 'Content-Length': end - start + 1,
        'Content-Range': `bytes ${start}-${end}/${stat.size}`, 'Accept-Ranges': 'bytes',
      });
      fs.createReadStream(filePath, { start, end }).pipe(res);
    });
    return;
  }

  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404); res.end('Not Found'); return; }
    res.writeHead(200, { 'Content-Type': mime }); res.end(data);
  });
});

server.listen(PORT, () => {
  const url = `http://localhost:${PORT}/`;
  console.log(`PiPER-Digital-Twin running at ${url}`);
  console.log(`Analysis adapter: tools/analyze_video.py (PYTHON_BIN=${PYTHON})`);
  if (process.env.ROBOT_TWIN_NO_OPEN !== '1') {
    const cmd = process.platform === 'win32' ? `start "" ${url}`
      : process.platform === 'darwin' ? `open ${url}` : `xdg-open ${url}`;
    const { exec } = require('child_process');
    exec(cmd);
  }
});
