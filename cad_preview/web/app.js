import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';

const $ = (id) => document.getElementById(id);
const route = location.pathname.match(/^\/replay\/([^/]+)\/?$/);
const replaySlug = route ? decodeURIComponent(route[1]) : null;
const projectEndpoint = replaySlug ? `/api/replay/${encodeURIComponent(replaySlug)}` : '/api/project';
const statusEndpoint = replaySlug ? `${projectEndpoint}/status` : '/api/status';
if (replaySlug) {
  $('back-to-showcase').href = `/showcase/${encodeURIComponent(replaySlug)}`;
  $('back-to-showcase').hidden = false;
}
const viewport = $('viewport');
const scene = new THREE.Scene();
scene.background = new THREE.Color('#f0f1e9');
const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 10000);
camera.up.set(0, 0, 1);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
viewport.append(renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0x7c8e79, 2.6));
const sun = new THREE.DirectionalLight(0xfff8ec, 3.0);
sun.position.set(150, -200, 350);
scene.add(sun);
const fill = new THREE.DirectionalLight(0xdce8ff, 1.2);
fill.position.set(-150, 150, 100);
scene.add(fill);
const model = new THREE.Group();
scene.add(model);
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let project, stepIndex = 0, selectedId = null, playing = null;
let lastActivity = 0, loaded = false, pollBusy = false, loadingProject = false;
let geometries = new Map(), aliases = new Map(), visibility = new Map(), meshes = new Map();

function setConnection(state) {
  const offline = state !== 'running';
  $('connection').classList.toggle('offline', offline);
  $('connection').textContent = state === 'running' ? '預覽服務已連線' : state === 'stopping' ? '預覽服務即將停止' : '預覽服務已停止';
  $('offline-notice').hidden = !offline || !loaded;
  $('offline-notice').textContent = state === 'stopping'
    ? '預覽服務即將停止，已載入的模型仍可操作。'
    : '預覽服務已停止，目前仍可操作模型。重新整理前，請讓 Agent 開啟預覽。';
}

async function activity() {
  if (Date.now() - lastActivity < 3000) return;
  lastActivity = Date.now();
  try { await fetch('/api/activity', { method: 'POST', body: '{}', signal: AbortSignal.timeout(1500) }); }
  catch { /* Interaction and replay remain available without a server. */ }
}

function fit(direction = null) {
  if (!model.children.length) return;
  const bounds = new THREE.Box3().setFromObject(model);
  const center = bounds.getCenter(new THREE.Vector3());
  const radius = bounds.getBoundingSphere(new THREE.Sphere()).radius;
  const vertical = THREE.MathUtils.degToRad(camera.fov / 2);
  const horizontal = Math.atan(Math.tan(vertical) * camera.aspect);
  const distance = radius / Math.sin(Math.min(vertical, horizontal)) * 1.12;
  const offset = direction || camera.position.clone().sub(controls.target).normalize();
  if (offset.lengthSq() < 0.1) offset.set(1.5, -1.15, 1.7).normalize();
  controls.target.copy(center);
  camera.position.copy(center).addScaledVector(offset.normalize(), distance);
  camera.near = Math.max(0.01, radius / 1000);
  camera.far = Math.max(10000, distance * 20);
  camera.updateProjectionMatrix();
  controls.update();
  requestRender();
}

function resize() {
  const { width, height } = viewport.getBoundingClientRect();
  renderer.setSize(width, height);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  requestRender();
}
new ResizeObserver(resize).observe(viewport);
let renderPending = false;
function requestRender() {
  if (renderPending) return;
  renderPending = true;
  requestAnimationFrame(() => {
    renderPending = false;
    controls.update();
    renderer.render(scene, camera);
  });
}
controls.addEventListener('change', requestRender);

function label(entry) { return aliases.get(entry.id) || entry.label; }
function isVisible(entry) { return visibility.has(entry.id) ? visibility.get(entry.id) : entry.visible; }

function select(id) {
  selectedId = id;
  for (const [objectId, mesh] of meshes) {
    mesh.material.emissive.set(objectId === id ? '#3a683c' : '#000000');
    mesh.material.emissiveIntensity = 0.45;
  }
  document.querySelectorAll('.object-row').forEach(row => row.classList.toggle('selected', row.dataset.id === id));
  const entry = project.steps[stepIndex].objects.find(item => item.id === id);
  $('selection').hidden = !entry;
  $('selection-hint').hidden = Boolean(entry);
  if (entry) { $('object-name').value = label(entry); $('object-id').textContent = id; }
  requestRender();
}

function renderObjects() {
  const list = $('objects');
  list.replaceChildren();
  const entries = project.steps[stepIndex].objects;
  $('object-count').textContent = entries.length;
  for (const entry of entries) {
    const row = document.createElement('div');
    row.className = 'object-row';
    row.dataset.id = entry.id;
    row.classList.toggle('invisible', !isVisible(entry));
    const pick = document.createElement('button');
    pick.className = 'object-select';
    pick.title = `${label(entry)} · ${entry.id}`;
    const swatch = document.createElement('span');
    swatch.className = 'swatch'; swatch.style.backgroundColor = entry.color;
    const name = document.createElement('span');
    name.className = 'object-label'; name.textContent = label(entry);
    pick.append(swatch, name);
    pick.addEventListener('click', () => select(entry.id));
    const eye = document.createElement('button');
    eye.className = 'visibility';
    eye.textContent = isVisible(entry) ? '顯示' : '隱藏';
    eye.setAttribute('aria-label', `${isVisible(entry) ? '隱藏' : '顯示'} ${label(entry)}`);
    eye.setAttribute('aria-pressed', String(isVisible(entry)));
    eye.addEventListener('click', () => {
      visibility.set(entry.id, !isVisible(entry));
      meshes.get(entry.id).visible = isVisible(entry);
      renderObjects(); select(selectedId);
    });
    row.append(pick, eye); list.append(row);
  }
}

function showStep(index, userAction = true) {
  if (!project) return;
  if (userAction) { stopPlayback(); activity(); }
  stepIndex = Math.max(0, Math.min(project.steps.length - 1, Number(index)));
  for (const child of [...model.children]) { model.remove(child); child.material.dispose(); }
  meshes.clear();
  const step = project.steps[stepIndex];
  for (const entry of step.objects) {
    const material = new THREE.MeshStandardMaterial({ color: entry.color, roughness: 0.55, metalness: 0.08 });
    const mesh = new THREE.Mesh(geometries.get(entry.mesh), material);
    mesh.userData.objectId = entry.id;
    mesh.visible = isVisible(entry);
    model.add(mesh); meshes.set(entry.id, mesh);
  }
  $('step-position').textContent = `STEP ${String(stepIndex + 1).padStart(2, '0')} / ${String(project.steps.length).padStart(2, '0')} · ${project.units}`;
  $('step-title').textContent = step.title;
  $('step-description').textContent = step.description;
  $('scrubber').value = stepIndex;
  $('previous').disabled = stepIndex === 0;
  $('next').disabled = stepIndex === project.steps.length - 1;
  document.querySelectorAll('.step').forEach((button, index) => {
    button.classList.toggle('active', index === stepIndex);
    button.setAttribute('aria-current', index === stepIndex ? 'step' : 'false');
  });
  renderObjects(); select(selectedId);
}

function stopPlayback() {
  clearInterval(playing); playing = null;
  $('play').textContent = '播放';
}
function togglePlayback() {
  if (!project) return;
  if (playing) { stopPlayback(); return; }
  if (stepIndex === project.steps.length - 1) showStep(0, false);
  $('play').textContent = '暫停';
  playing = setInterval(() => {
    activity();
    if (stepIndex >= project.steps.length - 1) stopPlayback();
    else { showStep(stepIndex + 1, false); if (stepIndex === project.steps.length - 1) stopPlayback(); }
  }, 1500);
}

async function loadProject() {
  if (loadingProject) return;
  loadingProject = true;
  const nextGeometries = new Map();
  try {
    const response = await fetch(projectEndpoint, { cache: 'no-store', signal: AbortSignal.timeout(30000) });
    if (!response.ok) throw new Error('無法載入模型資料');
    const next = await response.json();
    if (next.schema !== 1 || !next.steps?.length) throw new Error('不支援的模型資料格式');
    for (const [id, mesh] of Object.entries(next.meshes)) {
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(mesh.positions, 3));
      geometry.setIndex(mesh.indices);
      geometry.computeVertexNormals(); geometry.computeBoundingSphere();
      nextGeometries.set(id, geometry);
    }
    for (const step of next.steps) for (const entry of step.objects) {
      if (!nextGeometries.has(entry.mesh)) throw new Error(`缺少模型資料：${entry.id}`);
    }
    const oldStep = project?.steps[stepIndex]?.id;
    stopPlayback();
    const previousGeometries = geometries;
    geometries = nextGeometries; project = next;
    $('project-title').textContent = next.title;
    document.title = `${next.title} · 模型步驟預覽`;
    $('step-count').textContent = next.steps.length;
    $('scrubber').max = next.steps.length - 1;
    $('steps').replaceChildren();
    next.steps.forEach((step, index) => {
      const button = document.createElement('button'); button.className = 'step';
      const number = document.createElement('span'); number.className = 'number'; number.textContent = String(index + 1).padStart(2, '0');
      const name = document.createElement('span'); name.textContent = step.title;
      button.append(number, name); button.addEventListener('click', () => showStep(index));
      $('steps').append(button);
    });
    showStep(Math.max(0, next.steps.findIndex(step => step.id === oldStep)), false);
    previousGeometries.forEach(geometry => geometry.dispose());
    $('data-status').textContent = `全部 ${next.steps.length} 個步驟已載入，可離線操作`;
    $('loading').hidden = true;
    if (!loaded) { resize(); fit(new THREE.Vector3(1.5, -1.15, 1.7)); }
    loaded = true;
    setConnection('running');
  } catch (error) {
    nextGeometries.forEach(geometry => geometry.dispose());
    if (!loaded) { $('loading').textContent = `預覽載入失敗：${error.message}`; $('data-status').textContent = '尚未載入模型'; }
    else $('data-status').textContent = '新版尚未載入，仍顯示上一版';
    throw error;
  } finally { loadingProject = false; }
}

async function poll() {
  if (pollBusy) return;
  pollBusy = true;
  try {
    const response = await fetch(statusEndpoint, { cache: 'no-store', signal: AbortSignal.timeout(1500) });
    if (!response.ok) throw new Error('Service unavailable');
    const status = await response.json();
    setConnection(status.state);
    if (!loaded || status.revision !== project.revision) await loadProject();
  } catch { setConnection('offline'); }
  finally { pollBusy = false; }
}

$('previous').addEventListener('click', () => showStep(stepIndex - 1));
$('next').addEventListener('click', () => showStep(stepIndex + 1));
$('play').addEventListener('click', togglePlayback);
$('scrubber').addEventListener('input', event => showStep(event.target.value));
$('fit').addEventListener('click', () => fit());
$('view-top').addEventListener('click', () => fit(new THREE.Vector3(0, 0.001, 1)));
$('view-iso').addEventListener('click', () => fit(new THREE.Vector3(1.5, -1.15, 1.7)));
$('object-name').addEventListener('input', event => {
  if (!selectedId) return;
  const value = event.target.value.trim();
  if (value) aliases.set(selectedId, value); else aliases.delete(selectedId);
  renderObjects();
  document.querySelectorAll('.object-row').forEach(row => row.classList.toggle('selected', row.dataset.id === selectedId));
});
$('copy-selection').addEventListener('click', async () => {
  const entry = project.steps[stepIndex].objects.find(item => item.id === selectedId);
  if (!entry) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify({ step: project.steps[stepIndex].id, object: entry.id, label: label(entry) }, null, 2));
    $('copy-selection').textContent = '已複製';
    setTimeout(() => { $('copy-selection').textContent = '複製選取資訊'; }, 1500);
  } catch { $('copy-selection').textContent = '請複製上方物件 ID'; }
});
let pointerStart = null;
renderer.domElement.addEventListener('pointerdown', event => { pointerStart = [event.clientX, event.clientY]; });
renderer.domElement.addEventListener('pointerup', event => {
  if (!project || !pointerStart || event.button !== 0 || Math.hypot(event.clientX - pointerStart[0], event.clientY - pointerStart[1]) > 5) return;
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.set((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1);
  raycaster.setFromCamera(pointer, camera);
  const hit = raycaster.intersectObjects([...meshes.values()].filter(mesh => mesh.visible), false)[0];
  select(hit ? hit.object.userData.objectId : null);
});
document.addEventListener('keydown', event => {
  if (['INPUT', 'TEXTAREA', 'BUTTON'].includes(event.target.tagName)) return;
  if (event.code === 'Space') { event.preventDefault(); togglePlayback(); }
  if (event.code === 'ArrowRight') { event.preventDefault(); showStep(stepIndex + 1); }
  if (event.code === 'ArrowLeft') { event.preventDefault(); showStep(stepIndex - 1); }
});
for (const event of ['pointerdown', 'pointermove', 'wheel', 'keydown', 'input']) {
  document.addEventListener(event, (e) => { if (e.isTrusted) activity(); }, { passive: true });
}
await poll();
setInterval(poll, 2000);
