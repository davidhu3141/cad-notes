const buttons = [...document.querySelectorAll('.thumbnail')];
const images = buttons.map(button => ({ src: button.dataset.src, alt: button.dataset.alt }));
const imageUrls = new Map();
const dialog = document.getElementById('image-dialog');
let current = 0;
let complete = images.length === 0;
let lastActivity = 0;
let polling = false;

function showImage(index, scroll = false) {
  if (!images.length) return;
  current = (index + images.length) % images.length;
  const image = images[current];
  const src = imageUrls.get(image.src) || image.src;
  for (const id of ['hero-image', 'large-image']) {
    const element = document.getElementById(id);
    element.src = src;
    element.alt = image.alt;
  }
  document.getElementById('image-caption').textContent = image.alt;
  document.getElementById('large-caption').textContent = `${current + 1} / ${images.length} · ${image.alt}`;
  document.getElementById('image-position').textContent = `${current + 1} / ${images.length}`;
  buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === current)));
  if (scroll) buttons[current].scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

buttons.forEach((button, index) => button.addEventListener('click', () => showImage(index)));
document.querySelectorAll('[data-previous]').forEach(button => button.addEventListener('click', () => showImage(current - 1, true)));
document.querySelectorAll('[data-next]').forEach(button => button.addEventListener('click', () => showImage(current + 1, true)));
document.getElementById('open-image')?.addEventListener('click', () => {
  showImage(current);
  dialog.showModal();
});
document.getElementById('close-image')?.addEventListener('click', () => dialog.close());
dialog?.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
document.addEventListener('keydown', event => {
  if (!dialog?.open) return;
  if (event.key === 'ArrowLeft') { event.preventDefault(); showImage(current - 1, true); }
  if (event.key === 'ArrowRight') { event.preventDefault(); showImage(current + 1, true); }
});

async function preloadImages() {
  if (!images.length) return;
  let loaded = 0;
  await Promise.allSettled(images.map(async image => {
    const response = await fetch(image.src, { signal: AbortSignal.timeout(60000) });
    if (!response.ok) throw new Error('Image unavailable');
    const objectUrl = URL.createObjectURL(await response.blob());
    imageUrls.set(image.src, objectUrl);
    // Both the gallery and the original inline images keep their own local URL.
    document.querySelectorAll('img[data-gallery-src]').forEach(element => {
      if (element.dataset.gallerySrc === image.src) element.src = objectUrl;
    });
    buttons.forEach(button => { if (button.dataset.src === image.src) button.querySelector('img').src = objectUrl; });
    loaded += 1;
    document.getElementById('image-status').textContent = `${loaded} / ${images.length} 張圖片已載入`;
    if (images[current].src === image.src) showImage(current);
  }));
  complete = loaded === images.length;
  if (complete) document.getElementById('image-status').textContent = `${loaded} 張圖片已完整載入`;
}

async function activity() {
  if (Date.now() - lastActivity < 3000) return;
  lastActivity = Date.now();
  try { await fetch('/api/activity', { method: 'POST', body: '{}', signal: AbortSignal.timeout(1500) }); }
  catch { /* The loaded page remains usable. */ }
}
async function poll() {
  if (polling) return;
  polling = true;
  let stopped = false;
  try {
    const response = await fetch('/api/status', { signal: AbortSignal.timeout(1500), cache: 'no-store' });
    if (!response.ok) throw new Error('Service unavailable');
    stopped = (await response.json()).state !== 'running';
  } catch { stopped = true; }
  finally { polling = false; }
  const notice = document.getElementById('service-notice');
  if (notice) {
    notice.hidden = !stopped;
    notice.textContent = complete
      ? '預覽服務已停止，目前頁面仍可瀏覽。開啟其他頁面或重新整理前，請讓 Agent 開啟預覽。'
      : '預覽服務已停止，尚未載入的圖片可能無法顯示。請讓 Agent 重新開啟預覽。';
  }
}
for (const name of ['pointerdown', 'pointermove', 'wheel', 'keydown', 'input']) {
  document.addEventListener(name, event => { if (event.isTrusted) activity(); }, { passive: true });
}
showImage(0);
preloadImages();
activity();
poll();
setInterval(poll, 2500);
