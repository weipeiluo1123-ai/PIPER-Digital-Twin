const NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip'];
const video = document.getElementById('batchVideo');
const canvas = document.getElementById('batchCanvas');
const ctx = canvas.getContext('2d');
const hint = document.getElementById('batchHint');
const queueEl = document.getElementById('batchQueue');
const progressEl = document.getElementById('batchProgress');
const statusEl = document.getElementById('batchStatus');
const titleEl = document.getElementById('batchTitle');
const saveNext = document.getElementById('batchSaveNext');
const submitBtn = document.getElementById('batchSubmit');
const downloadBtn = document.getElementById('batchDownload');

const STORAGE = 'piper_batch_seeds_v1';
let records = {};
try { records = JSON.parse(localStorage.getItem(STORAGE) || '{}'); } catch (_) { records = {}; }
let queue = [];
let index = 0;
let points = [];
let currentUrl = null;

function saveLocal() {
  localStorage.setItem(STORAGE, JSON.stringify(records));
}
function recordFor(file) { return records[file.name]; }
function setStatus(text) { statusEl.textContent = text; }

function renderQueue() {
  if (!queue.length) { queueEl.innerHTML = '<li class="muted">尚未选择视频</li>'; progressEl.textContent = '0 / 0'; return; }
  queueEl.innerHTML = queue.map((f, i) => {
    const done = recordFor(f);
    const cls = i === index ? 'current' : done ? 'done' : '';
    return `<li class="${cls}">${f.name}${done ? ' ✓' : ''}</li>`;
  }).join('');
  progressEl.textContent = `${index + 1} / ${queue.length}`;
  titleEl.textContent = queue[index]?.name || '载入视频';
  const doneCount = queue.filter(f => recordFor(f)).length;
  submitBtn.disabled = doneCount === 0;
  downloadBtn.disabled = doneCount === 0;
  submitBtn.textContent = `提交全部（${doneCount}/${queue.length}）`;
}

function draw() {
  if (!video.videoWidth) return;
  const maxW = 860;
  const scale = Math.min(1, maxW / video.videoWidth);
  const w = Math.round(video.videoWidth * scale);
  const h = Math.round(video.videoHeight * scale);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  ctx.drawImage(video, 0, 0, w, h);
  points.forEach((p, i) => {
    const x = p[0] * scale, y = p[1] * scale;
    ctx.strokeStyle = i < 3 ? '#22d3ee' : '#fb7185';
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(x, y, 12, 0, Math.PI * 2); ctx.stroke();
    ctx.fillStyle = '#fff';
    ctx.font = '13px monospace';
    ctx.fillText(`${i + 1} ${NAMES[i]}`, x + 16, y - 14);
  });
  saveNext.disabled = points.length !== NAMES.length;
}

function loadCurrent() {
  if (!queue.length) return;
  const file = queue[index];
  const rec = recordFor(file);
  points = rec ? rec.points_px.map(p => [...p]) : [];
  if (currentUrl) URL.revokeObjectURL(currentUrl);
  currentUrl = URL.createObjectURL(file);
  video.src = currentUrl;
  video.load();
  hint.textContent = `正在载入 ${file.name}…`;
  hint.classList.remove('hidden');
  const reveal = () => {
    video.currentTime = 0;
    hint.classList.add('hidden');
    draw();
  };
  if (video.readyState >= 2) reveal();
  else video.addEventListener('loadeddata', reveal, { once: true });
  renderQueue();
  setStatus(rec ? `已恢复 ${file.name} 的 ${rec.points_px.length} 个点` : `当前：${file.name}`);
}

document.getElementById('batchFiles').addEventListener('change', e => {
  queue = [...(e.target.files || [])].filter(f => f.type.startsWith('video/') || /\.(mp4|mov|webm|m4v)$/i.test(f.name));
  queue.sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'));
  index = 0;
  points = [];
  if (queue.length) loadCurrent(); else renderQueue();
});

canvas.addEventListener('click', e => {
  if (!video.videoWidth || points.length >= NAMES.length) return;
  const rect = canvas.getBoundingClientRect();
  const x = (e.clientX - rect.left) / rect.width * video.videoWidth;
  const y = (e.clientY - rect.top) / rect.height * video.videoHeight;
  points.push([Math.round(x), Math.round(y)]);
  draw();
});

document.getElementById('batchUndo').addEventListener('click', () => { points.pop(); draw(); });
document.getElementById('batchClear').addEventListener('click', () => { points = []; draw(); });

function saveCurrent(advance = true) {
  const file = queue[index];
  if (!file || points.length !== NAMES.length) return;
  records[file.name] = {
    filename: file.name,
    width: video.videoWidth,
    height: video.videoHeight,
    joint_names: NAMES,
    points_px: points.map(p => [...p]),
  };
  saveLocal();
  renderQueue();
  setStatus(`已保存 ${file.name}`);
  if (advance && index < queue.length - 1) { index += 1; points = []; loadCurrent(); }
  else if (advance) { renderQueue(); setStatus('全部保存，点击“提交全部”'); }
}

saveNext.addEventListener('click', () => saveCurrent(true));
document.getElementById('batchPrev').addEventListener('click', () => {
  if (index > 0) { index -= 1; loadCurrent(); }
});
document.getElementById('batchSkip').addEventListener('click', () => {
  if (index < queue.length - 1) { index += 1; points = []; loadCurrent(); }
  else setStatus('已经是最后一段');
});

function exportPayload() {
  return {
    robot: 'agx_piper',
    created_at: new Date().toISOString(),
    videos: queue.map(f => records[f.name]).filter(Boolean),
  };
}
function downloadJson() {
  const payload = exportPayload();
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'piper-batch-seeds.json';
  a.click();
}
downloadBtn.addEventListener('click', downloadJson);

submitBtn.addEventListener('click', async () => {
  const payload = exportPayload();
  if (!payload.videos.length) return;
  submitBtn.disabled = true;
  setStatus('提交中…');
  try {
    const res = await fetch('/api/seeds/batch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const j = await res.json();
    setStatus(`已提交 ${j.count} 段 → ${j.path}`);
  } catch (err) {
    setStatus(`提交失败：${err.message}\n可以点“下载 JSON”，把文件发给我`);
  } finally {
    submitBtn.disabled = false;
  }
});
