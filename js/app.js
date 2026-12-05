import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { loadPiper, setJointValues } from './piper-model.js';

let track = null;
const $ = id => document.getElementById(id);
const video = $('video');
const overlay = $('trackOverlay');
const overlayCtx = overlay.getContext('2d');
const sceneHost = $('scene');
const chart = $('jointChart');
const chartCtx = chart.getContext('2d');

const POINT_IDS = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6'];
const JOINT_LABELS = ['J1', 'J2', 'J3', 'J4', 'J5', 'J6'];
const POINT_LABELS = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip'];
let library = null;
let activeEntry = null;
let scene, camera, renderer, controls, model;
let playing = false;
let lastState = null;
let trail = null;
let trailPoints = [];

function fmt(t) {
  if (!Number.isFinite(t)) return '00:00.0';
  const m = Math.floor(t / 60), s = (t % 60).toFixed(1).padStart(4, '0');
  return `${String(m).padStart(2, '0')}:${s}`;
}

function sampleAt(time) {
  const s = track.samples;
  if (!s.length) return { t: time, p: Array(6).fill([0, 0]), boxes: Array(6).fill([0, 0, 0, 0]), q: [0, 0, 0, 0, 0, 0] };
  if (time <= s[0].t) return s[0];
  if (time >= s.at(-1).t) return s.at(-1);
  let lo = 0, hi = s.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (s[mid].t <= time) lo = mid; else hi = mid;
  }
  const a = s[lo], b = s[hi];
  const k = (time - a.t) / Math.max(1e-6, b.t - a.t);
  const lerp = (x, y) => x + (y - x) * k;
  const interpBox = (A, B) => A.map((v, i) => lerp(v, B[i]));
  return {
    t: time,
    p: a.p.map((p, i) => [lerp(p[0], b.p[i][0]), lerp(p[1], b.p[i][1])]),
    boxes: a.boxes.map((box, i) => interpBox(box, b.boxes[i])),
    q: a.q.map((v, i) => lerp(v, b.q[i])),
  };
}

function mapToPiper(sample) {
  // The tracked quantities are projected link orientations, not calibrated
  // encoder angles. This offset/sign mapping is a visual-proxy calibration.
  const gain = Number($('syncGain')?.value || 1.35);
  const base = track.samples[0].q;
  const sign = activeEntry.qSign || [1, 1, 1, 1, 1, 1];
  return activeEntry.q0.map((v, i) => v + gain * sign[i] * (sample.q[i] - base[i]));
}

function initScene() {
  scene = new THREE.Scene();
  scene.background = new THREE.Color('#07111f');
  camera = new THREE.PerspectiveCamera(36, 1, 0.01, 30);
  camera.position.set(0.92, 0.82, 1.16);
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.25;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  sceneHost.appendChild(renderer.domElement);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0.30, 0);
  controls.enableDamping = true;
  controls.minDistance = 0.45;
  controls.maxDistance = 3.0;
  scene.add(new THREE.HemisphereLight('#d9efff', '#1b2b3c', 2.1));
  const key = new THREE.DirectionalLight('#fff4df', 3.4);
  key.position.set(2, 3, 2);
  key.castShadow = true;
  scene.add(key);
  const fill = new THREE.DirectionalLight('#61a6ca', 1.2);
  fill.position.set(-2, 1.8, -2);
  scene.add(fill);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 2.4),
    new THREE.MeshStandardMaterial({ color: '#0b1b2b', roughness: 0.9 }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.008;
  floor.receiveShadow = true;
  scene.add(floor);
  const grid = new THREE.GridHelper(1.5, 30, '#285064', '#183044');
  grid.position.y = -0.006;
  scene.add(grid);
  initTrail();
  const resize = () => {
    const w = sceneHost.clientWidth, h = sceneHost.clientHeight;
    if (!w || !h) return;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
    renderer.render(scene, camera);
  };
  new ResizeObserver(resize).observe(sceneHost);
  resize();
}

async function loadModel() {
  try {
    $('modelStatus').textContent = '正在加载 PiPER URDF…';
    model = await loadPiper(scene, './models/piper/piper_with_gripper.urdf', './models/piper/');
    $('modelStatus').textContent = '官方 PiPER URDF · 6 转动关节 + AGX 夹爪';
    renderer.render(scene, camera);
  } catch (err) {
    console.error(err);
    $('modelStatus').textContent = `模型加载失败：${err.message}`;
  }
}

function drawBoxes(sample) {
  const rect = overlay.getBoundingClientRect();
  const ratio = devicePixelRatio || 1;
  const w = Math.max(1, Math.round(rect.width * ratio));
  const h = Math.max(1, Math.round(rect.height * ratio));
  if (overlay.width !== w || overlay.height !== h) { overlay.width = w; overlay.height = h; }
  overlayCtx.clearRect(0, 0, w, h);
  const scale = Math.min(w / track.width, h / track.height);
  const ox = (w - track.width * scale) / 2;
  const oy = (h - track.height * scale) / 2;
  sample.boxes.forEach((box, i) => {
    const x = ox + box[0] * scale, y = oy + box[1] * scale;
    const bw = box[2] * scale, bh = box[3] * scale;
    const color = i < 3 ? '#22d3ee' : '#fb7185';
    overlayCtx.strokeStyle = color;
    overlayCtx.lineWidth = 2.5 * ratio;
    overlayCtx.strokeRect(x, y, bw, bh);
    overlayCtx.fillStyle = color;
    overlayCtx.font = `${11 * ratio}px "Microsoft YaHei", sans-serif`;
    overlayCtx.fillText(`${POINT_IDS[i]} ${POINT_LABELS[i]}`, x + 3 * ratio, y - 4 * ratio);
  });
}

function drawChart(sample) {
  const w = chart.width, h = chart.height;
  chartCtx.clearRect(0, 0, w, h);
  chartCtx.fillStyle = '#081421';
  chartCtx.fillRect(0, 0, w, h);
  const left = 52, right = w - 58, top = 20, bottom = h - 14;
  const rowH = (bottom - top) / 6;
  chartCtx.font = '11px monospace';
  for (let j = 0; j < 6; j++) {
    const vals = track.samples.map(s => s.q[j]).filter(Number.isFinite);
    const vmin = Math.min(...vals), vmax = Math.max(...vals);
    const lo = vmin - Math.max(0.02, (vmax - vmin) * 0.18);
    const hi = vmax + Math.max(0.02, (vmax - vmin) * 0.18);
    const y0 = top + rowH * j, yc = y0 + rowH / 2;
    chartCtx.strokeStyle = '#183044';
    chartCtx.beginPath(); chartCtx.moveTo(left, yc); chartCtx.lineTo(right, yc); chartCtx.stroke();
    chartCtx.fillStyle = j < 3 ? '#67e8f9' : '#fda4af';
    chartCtx.fillText(POINT_IDS[j], 10, yc + 4);
    chartCtx.strokeStyle = '#38bdf8';
    chartCtx.lineWidth = 1.2;
    chartCtx.beginPath();
    track.samples.forEach((s, i) => {
      const x = left + (right - left) * i / Math.max(1, track.samples.length - 1);
      const y = yc - (s.q[j] - lo) / (hi - lo) * rowH * 0.38;
      if (i === 0) chartCtx.moveTo(x, y); else chartCtx.lineTo(x, y);
    });
    chartCtx.stroke();
    const cx = left + (right - left) * Math.min(1, sample.t / track.duration);
    const cy = yc - (sample.q[j] - lo) / (hi - lo) * rowH * 0.38;
    chartCtx.fillStyle = '#fbbf24';
    chartCtx.beginPath(); chartCtx.arc(cx, cy, 3, 0, Math.PI * 2); chartCtx.fill();
    chartCtx.fillStyle = '#cfe8f7';
    chartCtx.fillText(sample.q[j].toFixed(2), right + 4, yc + 4);
  }
  chartCtx.fillStyle = '#94a3b8';
  chartCtx.fillText('projected point angles (visual proxy, rad) — P1..P6, current frame marked', left, 12);
}

function initTrail() {
  const positions = new Float32Array(3 * 160);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geo.setDrawRange(0, 0);
  const mat = new THREE.LineBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.95, depthTest: false });
  trail = new THREE.Line(geo, mat);
  trail.frustumCulled = false;
  trail.renderOrder = 19;
  scene.add(trail);
  trailPoints = [];
}

function updateTrail() {
  if (!trail || !model?.toolTip) return;
  model.root.updateMatrixWorld(true);
  const p = new THREE.Vector3();
  model.toolTip.getWorldPosition(p);
  trailPoints.push(p);
  if (trailPoints.length > 160) trailPoints.shift();
  const attr = trail.geometry.getAttribute('position');
  trailPoints.forEach((v, i) => attr.setXYZ(i, v.x, v.y, v.z));
  attr.needsUpdate = true;
  trail.geometry.setDrawRange(0, trailPoints.length);
}

function applyCameraPreset() {
  if (!camera || !controls) return;
  const cfg = activeEntry?.camera;
  if (!cfg) return;
  camera.position.set(...cfg.position);
  camera.fov = cfg.fov || 36;
  camera.updateProjectionMatrix();
  controls.target.set(...cfg.target);
  controls.enabled = !$('syncView').checked;
  controls.update();
  if (renderer && scene) renderer.render(scene, camera);
}

async function loadTrackEntry(entry) {
  if (!entry) throw new Error('missing entry');
  const response = await fetch(entry.track);
  if (!response.ok) throw new Error(`track load failed: HTTP ${response.status}`);
  track = await response.json();
  activeEntry = entry;
  trailPoints = [];
  if (trail) trail.geometry.setDrawRange(0, 0);
  $('sourceLabel').textContent = entry.label || entry.id;
  applyCameraPreset();
  video.pause();
  video.src = entry.video;
  video.load();
  video.addEventListener('loadedmetadata', () => {
    video.currentTime = 0;
    update();
    video.play().catch(() => {
      $('autoplayHint').textContent = '浏览器阻止自动播放，请点击播放';
    });
  }, { once: true });
  update();
}

async function loadEntry(id) {
  const entry = library?.entries.find(e => e.id === id);
  if (!entry) throw new Error(`unknown video entry: ${id}`);
  $('presetSelect').value = id;
  await loadTrackEntry(entry);
}

async function loadUploadedEntry(entry) {
  await loadTrackEntry(entry);
  const select = $('presetSelect');
  select.value = '';
  select.blur();
  $('sourceLabel').textContent = '上传结果（不加入默认列表）';
}

function update() {
  if (!track) return;
  const time = Math.min(video.currentTime || 0, track.duration);
  const sample = sampleAt(time);
  lastState = sample;
  drawBoxes(sample);
  drawChart(sample);
  if (model) {
    const q = mapToPiper(sample);
    setJointValues(model, q);
    updateTrail();
  }
  $('currentTime').textContent = fmt(time);
  $('duration').textContent = fmt(track.duration);
  $('seek').value = String(Math.round(time / track.duration * 1000));
  const mapped = mapToPiper(sample);
  $('qReadout').textContent = JOINT_LABELS.map((l, i) => `${l}=${mapped[i].toFixed(2)}`).join('  ');
  if (renderer && scene && camera) renderer.render(scene, camera);
}

function animate() {
  requestAnimationFrame(animate);
  controls.update();
  update();
}

function setJobStatus(text, cls = '') {
  const el = $('jobStatus');
  el.textContent = text || '';
  el.className = `job-status ${cls}`.trim();
}

async function pollJob(id) {
  for (let i = 0; i < 240; i++) {
    const res = await fetch(`/api/jobs/${id}`, { cache: 'no-store' });
    const job = await res.json();
    if (job.status === 'ready') {
      const entry = job.result?.entry;
      if (!entry) throw new Error('job ready without entry');
      await loadUploadedEntry(entry);
      setJobStatus('解析完成 · 已加载', 'ok');
      $('uploadVideo').disabled = false;
      return;
    }
    if (job.status === 'failed' || job.status === 'needs_model') {
      setJobStatus(job.message || job.status, 'err');
      $('uploadVideo').disabled = false;
      return;
    }
    setJobStatus(`分析中… ${job.status}`);
    await new Promise(r => setTimeout(r, 800));
  }
  setJobStatus('分析超时', 'err');
  $('uploadVideo').disabled = false;
}

async function uploadVideo(file) {
  if (!file) return;
  $('uploadVideo').disabled = true;
  setJobStatus('上传中…');
  try {
    const res = await fetch('/api/upload', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Filename': encodeURIComponent(file.name),
      },
      body: file,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const job = await res.json();
    setJobStatus(`已上传，${job.status}…`);
    await pollJob(job.id);
  } catch (err) {
    console.error(err);
    setJobStatus(`上传失败：${err.message}`, 'err');
    $('uploadVideo').disabled = false;
  }
}

function bindUI() {
  $('playBtn').addEventListener('click', () => {
    if (video.paused) video.play().catch(() => {}); else video.pause();
  });
  video.addEventListener('play', () => { playing = true; $('playBtn').textContent = 'Ⅱ'; });
  video.addEventListener('pause', () => { playing = false; $('playBtn').textContent = '▶'; });
  video.addEventListener('ended', () => { video.pause(); update(); });
  video.addEventListener('timeupdate', update);
  video.addEventListener('seeked', update);
  $('restartBtn').addEventListener('click', () => { video.currentTime = 0; video.pause(); update(); });
  $('seek').addEventListener('input', e => {
    video.currentTime = Number(e.target.value) / 1000 * track.duration;
    update();
  });
  $('speed').addEventListener('change', e => { video.playbackRate = Number(e.target.value); });
  $('uploadVideo').addEventListener('change', e => uploadVideo(e.target.files?.[0]));
  $('presetSelect').addEventListener('change', e => {
    loadEntry(e.target.value).catch(err => {
      console.error(err);
      $('autoplayHint').textContent = `视频切换失败：${err.message}`;
    });
  });
  $('syncGain').addEventListener('input', e => {
    $('gainValue').textContent = `${Number(e.target.value).toFixed(2)}×`;
    update();
  });
  $('resetView').addEventListener('click', applyCameraPreset);
  $('syncView').addEventListener('change', applyCameraPreset);
  video.addEventListener('loadedmetadata', () => {
    $('videoInfo').textContent = `${video.videoWidth}×${video.videoHeight} · ${video.duration.toFixed(2)}s`;
    $('videoPlaceholder').classList.add('hidden');
    update();
  });
  video.addEventListener('error', () => {
    $('videoPlaceholder').textContent = '视频无法播放，请确认数据集文件存在';
    $('videoPlaceholder').classList.remove('hidden');
  });
}

async function main() {
  bindUI();
  initScene();
  await loadModel();
  try {
    const res = await fetch('./data/library.json');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    library = await res.json();
    const select = $('presetSelect');
    select.innerHTML = '<option value="" hidden>上传结果</option>' + library.entries.map(e => `<option value="${e.id}">${e.label}</option>`).join('');
    const requested = new URLSearchParams(location.search).get('video');
    const first = library.entries.some(e => e.id === requested) ? requested : library.entries[0].id;
    await loadEntry(first);
  } catch (err) {
    console.error(err);
    $('modelStatus').textContent = `输入库加载失败：${err.message}`;
    $('autoplayHint').textContent = '请检查 data/library.json 和 track 文件';
  }
  animate();
}

main();
