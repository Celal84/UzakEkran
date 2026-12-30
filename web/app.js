'use strict';
const VERSION = '__VERSION__';
const $ = (id) => document.getElementById(id);
const LS = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
  del(k) { try { localStorage.removeItem(k); } catch (e) {} },
};
const QUAL = { low: { w: 960, q: 45 }, mid: { w: 1366, q: 60 }, high: { w: 1920, q: 75 } };
const settings = Object.assign({ mode: 'pad', qual: 'mid', mon: 1, speed: 1.4, btns: true, loupe: false }, LS.get('ue_set', {}));
const saveSettings = () => LS.set('ue_set', settings);

let pair = null;      // {topic, token}
let base = null;      // https://xxx.trycloudflare.com
let ws = null;
let wantConnected = true;
let retryTimer = null;
let hello = null;
let seenTs = 0;        // PC'nin adresi son duyurduğu zaman (sn)

// ---------------- Ekranlar ----------------
function show(id) {
  for (const s of ['pair', 'connect', 'remote']) $(s).classList.toggle('hidden', s !== id);
}
function toast(msg, ms = 2200) {
  const t = $('toast'); t.textContent = msg; t.classList.remove('hidden');
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add('hidden'), ms);
}

// ---------------- Eşleştirme ----------------
function parsePair(text) {
  const m = /#?p=([a-z0-9]{10,64})\.([A-Za-z0-9_-]{16,128})/.exec(text || '');
  return m ? { topic: m[1], token: m[2] } : null;
}
function initPair() {
  const fromHash = parsePair(location.hash);
  if (fromHash) LS.set('ue_pair', fromHash);
  pair = fromHash || LS.get('ue_pair', null);
  if (!pair) { show('pair'); return false; }
  return true;
}
$('pairBtn').onclick = () => {
  const p = parsePair($('pairInput').value.trim());
  if (!p) { $('pairErr').textContent = 'Bağlantı tanınmadı. PC penceresindeki bağlantıyı aynen yapıştır.'; return; }
  LS.set('ue_pair', p);
  location.hash = 'p=' + p.topic + '.' + p.token;
  pair = p; start();
};
function unpair() {
  if (!confirm('Bu telefonun eşleşmesi kaldırılsın mı? Tekrar QR kod okutman gerekir.')) return;
  wantConnected = false; if (ws) ws.close();
  LS.del('ue_pair'); pair = null; history.replaceState(null, '', location.pathname);
  closeSheets(); show('pair');
}
$('unpair1').onclick = unpair; $('unpair2').onclick = unpair;
// açılışta yanlışlıkla basılmasın: düğme ancak bağlantıya dokununca ya da eşleşme geçersizse görünür
const showUnpair = (on) => { $('unpair1').classList.toggle('hidden', !on); $('pairHelpBtn').classList.toggle('hidden', on); };
$('pairHelpBtn').onclick = () => showUnpair(true);

// ---------------- Bilgisayarı bul ve bağlan ----------------
async function resolveBase() {
  if (/\.trycloudflare\.com$/.test(location.hostname)) return location.origin;
  const r = await fetch(`https://ntfy.sh/${pair.topic}/json?poll=1&since=12h`, { cache: 'no-store' });
  if (!r.ok) throw new Error('Adres servisine ulaşılamadı');
  const lines = (await r.text()).trim().split('\n').filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i--) {
    try {
      const ev = JSON.parse(lines[i]);
      if (ev.event === 'message') { const m = JSON.parse(ev.message); if (/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(m.url)) { seenTs = m.ts || ev.time || 0; return m.url; } }
    } catch (e) {}
  }
  return null;
}
async function api(path, opts = {}) {
  opts.headers = Object.assign({ 'X-Token': pair.token }, opts.headers || {});
  const r = await fetch(base + path, opts);
  if (!r.ok) { const e = new Error(await r.text() || r.statusText); e.status = r.status; throw e; }
  return r;
}
function scheduleRetry(sec) {
  clearTimeout(retryTimer);
  if (wantConnected) retryTimer = setTimeout(connect, sec * 1000);
}
async function connect() {
  clearTimeout(retryTimer);
  if (!pair) return;
  wantConnected = true;
  show('connect');
  showUnpair(false);
  $('connMsg').textContent = 'Bilgisayar aranıyor…';
  $('connHint').textContent = '';
  try {
    base = await resolveBase();
    if (!base) {
      $('connMsg').textContent = 'Bilgisayar bulunamadı';
      $('connHint').textContent = 'PC açık ve Uzak Ekran çalışıyor olmalı. Yeni açıldıysa 1 dk içinde görünür.';
      return scheduleRetry(10);
    }
    $('connMsg').textContent = 'Bağlanılıyor…';
    await api('/api/info');
  } catch (e) {
    if (e.status === 401) {
      $('connMsg').textContent = 'Eşleşme geçersiz'; showUnpair(true);
      $('connHint').textContent = 'PC\'de eşleşme sıfırlanmış. "Eşleşmeyi kaldır" deyip yeni QR kodu okut.';
      return;
    }
    const ageMin = seenTs ? Math.round((Date.now() / 1000 - seenTs) / 60) : null;
    const seen = seenTs ? new Date(seenTs * 1000).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' }) : '?';
    const why = e.status ? `sunucu yanıtı ${e.status}` : 'bağlantı kurulamadı; PC yeni açıldıysa adres 15 dk\'ya kadar gecikebilir';
    if (ageMin !== null && ageMin > 20) {
      $('connMsg').textContent = 'Bilgisayar çevrimdışı görünüyor';
      $('connHint').textContent = `PC en son ${seen} saatinde görüldü (${ageMin} dk önce). PC açık mı, uykuda mı, Uzak Ekran çalışıyor mu? Tekrar deneniyor…`;
    } else {
      $('connMsg').textContent = 'Bilgisayara ulaşılamadı';
      $('connHint').textContent = `PC ${seen} saatinde görüldü ama yanıt vermiyor (${why}). Tekrar deneniyor…`;
    }
    return scheduleRetry(8);
  }
  openSocket();
}
$('connRetry').onclick = connect;

function openSocket() {
  if (ws) { ws.onclose = null; ws.close(); }
  ws = new WebSocket(base.replace(/^http/, 'ws') + '/ws?t=' + encodeURIComponent(pair.token));
  ws.binaryType = 'arraybuffer';
  ws.onopen = () => { sendCfg(); };
  ws.onmessage = (ev) => {
    if (typeof ev.data === 'string') return onText(JSON.parse(ev.data));
    onFrame(ev.data);
  };
  ws.onclose = () => {
    $('dot').classList.remove('ok');
    releaseWake();
    if (!wantConnected) { show('connect'); $('connMsg').textContent = 'Bağlantı kesildi'; $('connHint').textContent = ''; return; }
    toast('Bağlantı koptu, yeniden bağlanılıyor…');
    scheduleRetry(2);
  };
}
function send(obj) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); }
function sendCfg() { const q = QUAL[settings.qual] || QUAL.mid; send({ t: 'cfg', mon: settings.mon, w: q.w, q: q.q, on: !document.hidden }); }

function onText(m) {
  if (m.t === 'hello') {
    hello = m;
    $('pcName').textContent = m.name;
    $('dot').classList.add('ok');
    show('remote'); layout(); requestWake();
    fillMonitors(m.mons);
    $('verInfo').textContent = `Telefon uygulaması v${VERSION} · PC uygulaması v${m.v}`;
    $('pcUpd').classList.toggle('hidden', !m.update);
    if (m.update) $('pcUpd').textContent = `PC uygulamasını güncelle (v${m.update[0]})`;
  } else if (m.t === 'msg') toast(m.s, 4000);
}

// ---------------- Görüntü ----------------
const canvas = $('screen'), ctx = canvas.getContext('2d');
const view = $('view');
let frameW = 0, frameH = 0, cur = { x: 0.5, y: 0.5 }, lastBitmap = null;
let zoom = 1, panX = 0, panY = 0; // zoom: sığdırmaya göre çarpan
let fpsCount = 0, lastFrameAt = 0;

async function onFrame(buf) {
  const dv = new DataView(buf);
  const cx = dv.getFloat32(0, true), cy = dv.getFloat32(4, true);
  const w = dv.getUint16(8, true), h = dv.getUint16(10, true);
  try {
    const bmp = await createImageBitmap(new Blob([new Uint8Array(buf, 12)], { type: 'image/jpeg' }));
    if (w !== frameW || h !== frameH) { frameW = w; frameH = h; canvas.width = w; canvas.height = h; layout(); }
    if (lastBitmap && lastBitmap.close) lastBitmap.close();
    lastBitmap = bmp;
    if (!padMoving) cur = { x: cx, y: cy };
    draw();
  } catch (e) {}
  send({ t: 'ack' });
  fpsCount++; lastFrameAt = performance.now();
}
function draw() {
  if (!lastBitmap) return;
  ctx.drawImage(lastBitmap, 0, 0, frameW, frameH);
  if (cur.x >= 0 && cur.x <= 1 && cur.y >= 0 && cur.y <= 1) {
    const x = cur.x * frameW, y = cur.y * frameH, s = Math.max(14, frameW / 90);
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, y + s); ctx.lineTo(x + s * 0.28, y + s * 0.75);
    ctx.lineTo(x + s * 0.7, y + s * 0.7); ctx.closePath();
    ctx.fillStyle = '#fff'; ctx.strokeStyle = '#000'; ctx.lineWidth = Math.max(1.5, s / 10);
    ctx.fill(); ctx.stroke();
  }
  drawLoupe();
}
// İmlecin çevresini ekrandaki boyutunun 2,5 katı gösterir
const LOUPE_D = 170, LOUPE_X = 2.5;
let loupePending = false;
function drawLoupe() { // aynı karede birden çok istek tek çizime iner
  if (loupePending) return;
  loupePending = true; requestAnimationFrame(paintLoupe);
}
function paintLoupe() {
  loupePending = false;
  const l = $('loupe');
  const on = settings.btns && settings.loupe && !!lastBitmap && !!frameW &&
    cur.x >= 0 && cur.x <= 1 && cur.y >= 0 && cur.y <= 1; // imleç başka monitördeyse gizle
  l.classList.toggle('hidden', !on);
  if (!on) return;
  const dpr = window.devicePixelRatio || 1, px = Math.round(LOUPE_D * dpr);
  if (l.width !== px) l.width = l.height = px;
  const s = fitScale() * zoom, src = LOUPE_D / (s * LOUPE_X), fx = cur.x * frameW, fy = cur.y * frameH;
  const c = l.getContext('2d');
  c.fillStyle = '#000'; c.fillRect(0, 0, px, px);
  c.drawImage(canvas, fx - src / 2, fy - src / 2, src, src, 0, 0, px, px);
  // görünür alan: klavye açıkken iOS sayfayı kaydırır
  const r = view.getBoundingClientRect(), vv = window.visualViewport;
  const minY = Math.max(0, (vv ? vv.offsetTop : 0) - r.top) + 4;
  const maxY = Math.min(view.clientHeight, (vv ? vv.offsetTop + vv.height : innerHeight) - r.top) - 4;
  const x = fx * s + panX, y = fy * s + panY, clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi));
  let left = clamp(x - LOUPE_D / 2, 4, view.clientWidth - LOUPE_D - 4), top = y - LOUPE_D - 30; // parmak kapatmasın diye üstte
  if (top < minY) top = y + 40;
  if (top + LOUPE_D > maxY) { // üstte de altta da yer yok: yanına koy
    top = clamp(y - LOUPE_D / 2, minY, maxY - LOUPE_D);
    left = x + 40 + LOUPE_D <= view.clientWidth ? x + 40 : Math.max(4, x - 40 - LOUPE_D);
  }
  l.style.transform = `translate(${left}px,${top}px)`;
}
if (window.visualViewport) ['resize', 'scroll'].forEach(n => window.visualViewport.addEventListener(n, () => drawLoupe()));
setInterval(() => { $('stats').textContent = fpsCount + ' fps'; fpsCount = 0; }, 1000);

function fitScale() {
  if (!frameW) return 1;
  return Math.min(view.clientWidth / frameW, view.clientHeight / frameH);
}
function clampPan() {
  const s = fitScale() * zoom, cw = frameW * s, ch = frameH * s, vw = view.clientWidth, vh = view.clientHeight;
  panX = cw <= vw ? (vw - cw) / 2 : Math.min(0, Math.max(vw - cw, panX));
  const extra = zoom > 1.01 && !$('hstrip').classList.contains('hidden') ? 54 : 0; // yatay şeridin payı
  panY = ch <= vh ? (vh - ch) / 2 : Math.min(0, Math.max(vh - ch - extra, panY));
}
function layout() {
  clampPan();
  const s = fitScale() * zoom;
  canvas.style.transform = `translate(${panX}px,${panY}px) scale(${s})`;
  drawLoupe();
}
window.addEventListener('resize', () => setTimeout(layout, 120));
function zoomAt(newZoom, px, py) {
  newZoom = Math.min(6, Math.max(1, newZoom));
  const s0 = fitScale() * zoom, s1 = fitScale() * newZoom;
  panX = px - (px - panX) * s1 / s0; panY = py - (py - panY) * s1 / s0;
  zoom = newZoom; layout();
}
function followCursor() { // touchpad modunda yakınken imleci görünür tut
  if (zoom <= 1.01) return;
  const s = fitScale() * zoom, x = cur.x * frameW * s + panX, y = cur.y * frameH * s + panY;
  const m = 40, vw = view.clientWidth, vh = view.clientHeight;
  if (x < m) panX += m - x; if (x > vw - m) panX -= x - (vw - m);
  if (y < m) panY += m - y; if (y > vh - m) panY -= y - (vh - m);
  layout();
}
function toNorm(clientX, clientY) {
  const r = canvas.getBoundingClientRect();
  return { x: Math.min(1, Math.max(0, (clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (clientY - r.top) / r.height)) };
}

// ---------------- Dokunma hareketleri ----------------
let g = null;           // aktif hareket
let padMoving = false, padMoveTimer = null;
let relAcc = { x: 0, y: 0 }, scrAcc = 0, scrAccX = 0, flushPending = false;
const HOLD_MS = 420, TAP_MS = 280, MOVE_TOL = 9;

function flush() {
  flushPending = false;
  if (relAcc.x || relAcc.y) { send({ t: 'rel', dx: relAcc.x, dy: relAcc.y }); relAcc = { x: 0, y: 0 }; }
  const sy = Math.trunc(scrAcc), sx = Math.trunc(scrAccX);
  if (sy || sx) { send({ t: 'scroll', dy: sy, dx: sx }); scrAcc -= sy; scrAccX -= sx; }
}
function queueFlush() { if (!flushPending) { flushPending = true; requestAnimationFrame(flush); } }
function viewTouches(e) { return Array.from(e.touches).filter(t => view.contains(t.target)); } // düğme/şerit parmakları sayılmaz
function touchList(e) { return viewTouches(e).map(t => ({ x: t.clientX, y: t.clientY })); }
function dist(a, b) { return Math.hypot(a.x - b.x, a.y - b.y); }
function mid(a, b) { return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; }
function vib() { if (navigator.vibrate) navigator.vibrate(15); }

view.addEventListener('touchstart', (e) => {
  e.preventDefault();
  const ts = touchList(e);
  if (ts.length === 1) {
    if (g && g.timer) clearTimeout(g.timer);
    if (g && g.drag) send({ t: 'btn', b: 'left', d: false });
    g = { n: 1, start: ts[0], last: ts[0], t0: Date.now(), moved: false, hold: false, drag: false };
    g.timer = setTimeout(() => {
      if (!g || g.moved || g.n !== 1) return;
      g.hold = true; vib();
      if (settings.mode === 'pad') { g.drag = true; send({ t: 'btn', b: 'left', d: true }); }
    }, HOLD_MS);
  } else if (ts.length >= 2) {
    if (g && g.timer) clearTimeout(g.timer);
    if (g && g.drag) send({ t: 'btn', b: 'left', d: false });
    g = { n: 2, t0: g && g.n === 2 ? g.t0 : Date.now(), d0: dist(ts[0], ts[1]), m0: mid(ts[0], ts[1]),
          last: mid(ts[0], ts[1]), z0: zoom, kind: null, moved: false, n3: ts.length >= 3 };
  }
}, { passive: false });

view.addEventListener('touchmove', (e) => {
  e.preventDefault();
  if (!g) return;
  const ts = touchList(e);
  if (g.n === 1 && ts.length === 1) {
    const p = ts[0], dx = p.x - g.last.x, dy = p.y - g.last.y;
    if (!g.moved && dist(p, g.start) > MOVE_TOL) { g.moved = true; if (!g.hold) clearTimeout(g.timer); }
    g.last = p;
    if (!g.moved) return;
    if (settings.mode === 'pad') {
      const sp = Math.hypot(dx, dy), acc = 1 + Math.min(2.5, sp / 12);
      const k = settings.speed * acc / (view.clientWidth * 1.1);
      relAcc.x += dx * k; relAcc.y += dy * k * (frameW && frameH ? frameW / frameH : 1.7);
      // anlık imleç tahmini (gecikmeyi gizler)
      padMoving = true; clearTimeout(padMoveTimer); padMoveTimer = setTimeout(() => padMoving = false, 350);
      cur = { x: Math.min(1, Math.max(0, cur.x + dx * k)), y: Math.min(1, Math.max(0, cur.y + dy * k * (frameW / frameH || 1.7))) };
      draw(); followCursor(); queueFlush();
    } else {
      if (g.hold) {
        const n = toNorm(p.x, p.y);
        if (!g.drag) { g.drag = true; const s = toNorm(g.start.x, g.start.y); send({ t: 'move', x: s.x, y: s.y }); send({ t: 'btn', b: 'left', d: true }); }
        send({ t: 'move', x: n.x, y: n.y });
      } else { scrAcc += dy * 2.5; scrAccX -= dx * 2.5; queueFlush(); }
    }
  } else if (g.n === 2 && ts.length >= 2) {
    const d = dist(ts[0], ts[1]), m = mid(ts[0], ts[1]);
    if (!g.kind) {
      if (Math.abs(d - g.d0) > 24) g.kind = 'zoom';
      else if (dist(m, g.m0) > 10) g.kind = (settings.mode === 'pad' || zoom <= 1.01) ? 'scroll' : 'pan';
    }
    if (g.kind) g.moved = true;
    const r = view.getBoundingClientRect();
    if (g.kind === 'zoom') {
      zoomAt(g.z0 * d / g.d0, m.x - r.left, m.y - r.top);
      if (zoom > 1.01) { panX += m.x - g.last.x; panY += m.y - g.last.y; layout(); }
    } else if (g.kind === 'pan') {
      panX += m.x - g.last.x; panY += m.y - g.last.y; layout();
    } else if (g.kind === 'scroll') {
      scrAcc += (m.y - g.last.y) * 3; scrAccX -= (m.x - g.last.x) * 3; queueFlush();
    }
    g.last = m;
  }
}, { passive: false });

view.addEventListener('touchend', (e) => {
  e.preventDefault();
  if (!g) return;
  const left = viewTouches(e).length;
  if (g.n === 1 && left === 0) {
    clearTimeout(g.timer);
    const quick = Date.now() - g.t0 < TAP_MS;
    if (g.drag) send({ t: 'btn', b: 'left', d: false });
    else if (settings.mode === 'pad') { if (!g.moved && quick) send({ t: 'click', b: 'left' }); }
    else if (!g.moved) {
      const n = toNorm(g.start.x, g.start.y);
      if (g.hold) { send({ t: 'move', x: n.x, y: n.y }); send({ t: 'click', b: 'right' }); armRight(false); }
      else { cur = n; draw(); send({ t: 'move', x: n.x, y: n.y }); send({ t: 'click', b: rightArmed ? 'right' : 'left' }); armRight(false); }
    }
    g = null;
  } else if (g.n === 2 && left === 0) {
    if (!g.moved && Date.now() - g.t0 < 350) {
      if (g.n3) toggleKbd();
      else if (settings.mode === 'pad') send({ t: 'click', b: 'right' });
    }
    g = null;
  } else if (g.n === 2 && left === 1) {
    g.n3 = g.n3; // ikinci parmak kalkınca bekle; tamamen bitince değerlendir
  }
}, { passive: false });
view.addEventListener('touchcancel', () => { if (g && g.drag) send({ t: 'btn', b: 'left', d: false }); g = null; });

// ---------------- Kaydırma şeridi ve sağ tık düğmesi ----------------
function dropGesture() { // görüntüde duran parmak sürükleme başlatmasın
  if (!g) return;
  clearTimeout(g.timer); if (g.drag) send({ t: 'btn', b: 'left', d: false }); g = null;
}
let rightArmed = false;   // dokunmatik modda: sonraki dokunuş sağ tık
function armRight(on) { rightArmed = on; $('bRight').classList.toggle('on', on); }
$('bRight').addEventListener('touchstart', (e) => { e.preventDefault(); dropGesture(); }, { passive: false });
$('bRight').addEventListener('touchend', (e) => {
  e.preventDefault(); vib();
  if (settings.mode === 'pad') send({ t: 'click', b: 'right' });
  else { armRight(!rightArmed); if (rightArmed) toast('Sağ tıklanacak yere dokun'); }
});
$('bLoupe').addEventListener('touchstart', (e) => { e.preventDefault(); dropGesture(); }, { passive: false });
$('bLoupe').addEventListener('touchend', (e) => {
  e.preventDefault(); vib();
  settings.loupe = !settings.loupe; saveSettings();
  $('bLoupe').classList.toggle('on', settings.loupe); drawLoupe();
});
// Şeritler: içerik parmağı takip eder (iki parmak hareketiyle aynı yön)
function bindStrip(el, move) {
  let id = null, last = null;
  const mine = (e) => Array.from(e.changedTouches).find(t => t.identifier === id);
  el.addEventListener('touchstart', (e) => {
    e.preventDefault();
    dropGesture();
    if (id !== null && Array.from(e.touches).some(t => t.identifier === id)) return;
    const c = e.changedTouches[0]; id = c.identifier; last = { x: c.clientX, y: c.clientY }; vib();
  }, { passive: false });
  el.addEventListener('touchmove', (e) => {
    e.preventDefault();
    const t = mine(e); if (!t) return;
    move(t.clientX - last.x, t.clientY - last.y); last = { x: t.clientX, y: t.clientY }; queueFlush();
  }, { passive: false });
  ['touchend', 'touchcancel'].forEach(n => el.addEventListener(n, (e) => { if (mine(e)) id = null; }));
}
bindStrip($('strip'), (dx, dy) => { scrAcc += dy * 4; });
bindStrip($('hstrip'), (dx) => { scrAccX -= dx * 4; });

// ---------------- Klavye ----------------
const kbd = $('kbd');
const SENTINEL = '  ';
let mods = new Set();
function resetKbd() { kbd.value = SENTINEL; try { kbd.setSelectionRange(2, 2); } catch (e) {} }
function toggleKbd() {
  if (document.activeElement === kbd) { kbd.blur(); return; }
  resetKbd(); kbd.focus();
}
kbd.addEventListener('focus', () => { $('keys').classList.remove('hidden'); $('bKbd').classList.add('on'); setTimeout(layout, 300); });
kbd.addEventListener('blur', () => { $('keys').classList.add('hidden'); $('bKbd').classList.remove('on'); clearMods(); setTimeout(layout, 300); });
$('bKbd').addEventListener('touchend', (e) => { e.preventDefault(); toggleKbd(); });
$('bKbd').addEventListener('click', (e) => { e.preventDefault(); });

function clearMods() { mods.clear(); document.querySelectorAll('#keys [data-mod]').forEach(b => b.classList.remove('on')); }
function sendKey(k) {
  if (mods.size) { send({ t: 'hot', k: [...mods, k] }); clearMods(); }
  else send({ t: 'key', k });
}
function sendText(s) {
  if (mods.size && s.length === 1) { send({ t: 'hot', k: [...mods, s.toLowerCase()] }); clearMods(); }
  else send({ t: 'text', s });
}
const KEYMAP = { Enter: 'enter', Backspace: 'backspace', Tab: 'tab', Escape: 'esc', ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down', Delete: 'delete', Home: 'home', End: 'end', PageUp: 'pageup', PageDown: 'pagedown' };
kbd.addEventListener('keydown', (e) => {
  const k = KEYMAP[e.key];
  if (k) { e.preventDefault(); sendKey(k); resetKbd(); }
});
kbd.addEventListener('beforeinput', (e) => {
  e.preventDefault();
  const t = e.inputType;
  if (t === 'insertText' || t === 'insertReplacementText' || t === 'insertFromPaste') {
    const s = e.data || (e.dataTransfer && e.dataTransfer.getData('text/plain')) || '';
    if (s) sendText(s);
  } else if (t === 'insertLineBreak' || t === 'insertParagraph') sendKey('enter');
  else if (t === 'deleteContentBackward' || t === 'deleteWordBackward') sendKey('backspace');
  else if (t === 'deleteContentForward') sendKey('delete');
  resetKbd();
});
kbd.addEventListener('input', () => { // beforeinput iptal edilemediyse yedek yol
  const v = kbd.value;
  if (v.startsWith(SENTINEL) && v.length > 2) sendText(v.slice(2));
  else if (v.length < 2) sendKey('backspace');
  resetKbd();
});
document.querySelectorAll('#keys button').forEach(b => {
  b.addEventListener('touchstart', (e) => e.preventDefault(), { passive: false }); // klavye kapanmasın
  b.addEventListener('touchend', (e) => {
    e.preventDefault();
    if (b.dataset.mod) { const m = b.dataset.mod; if (mods.has(m)) { mods.delete(m); b.classList.remove('on'); } else { mods.add(m); b.classList.add('on'); } }
    else sendKey(b.dataset.k);
  });
});

// ---------------- Paneller ----------------
function openSheet(id) { closeSheets(); kbd.blur(); $('sheetBg').classList.remove('hidden'); $(id).classList.remove('hidden'); }
function closeSheets() { $('sheetBg').classList.add('hidden'); document.querySelectorAll('.sheet').forEach(s => s.classList.add('hidden')); }
$('sheetBg').onclick = closeSheets;
document.querySelectorAll('.sheet .close').forEach(b => b.onclick = closeSheets);
$('bShort').onclick = () => openSheet('shShort');
$('bFiles').onclick = () => { openSheet('shFiles'); listDir(LS.get('ue_dir', '')); };
$('bSet').onclick = () => { openSheet('shSet'); loadUsage(); };
async function loadUsage() {
  const box = $('usage');
  box.textContent = 'Sorgulanıyor…';
  const clock = (ts) => new Date(ts * 1000).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
  const quota = (u, unit) => !u ? 'bilgi alınamadı' :
    `<b>${+u.left} / ${+u.limit}</b> ${unit} kaldı` + (u.reset ? ` · ${clock(u.reset)}'de yenilenir` : '') +
    `<progress max="${+u.limit}" value="${+u.left}"></progress>`;
  try {
    const d = await (await api('/api/usage')).json();
    box.innerHTML =
      `<p>Adres duyurusu (ntfy.sh, günlük)<br>${quota(d.ntfy, 'mesaj')}</p>` +
      `<p>Güncelleme denetimi (GitHub, saatlik)<br>${quota(d.github, 'sorgu')}</p>` +
      `<p>Cloudflare tüneli: kota yok, ücretsiz<br>` +
      (d.tunnel.since ? `Adres ${clock(d.tunnel.since)}'den beri açık · bu açılışta ${+d.tunnel.count} adres alındı` : '') + `</p>`;
  } catch (e) {
    box.textContent = e.status === 404 ? 'Bu bilgi için bilgisayardaki programı güncelle.' : 'Bilgi alınamadı.';
  }
}
$('bMode').onclick = () => { settings.mode = settings.mode === 'pad' ? 'touch' : 'pad'; saveSettings(); applySettingsUI(); toast(settings.mode === 'pad' ? 'Touchpad modu' : 'Dokunmatik mod'); };

document.querySelectorAll('[data-hot]').forEach(b => b.onclick = () => { send({ t: 'hot', k: b.dataset.hot.split(',') }); toast(b.textContent, 900); });
document.querySelectorAll('[data-key]').forEach(b => b.onclick = () => { send({ t: 'key', k: b.dataset.key }); toast(b.textContent, 900); });
document.querySelectorAll('[data-sys]').forEach(b => b.onclick = () => {
  if (b.dataset.confirm && !confirm(b.dataset.confirm)) return;
  send({ t: 'sys', a: b.dataset.sys }); toast(b.textContent, 1500); closeSheets();
});
$('runBtn').onclick = () => {
  const cmd = prompt('Çalıştırılacak program ya da komut (ör. notepad, calc, chrome, cmd):');
  if (!cmd) return;
  closeSheets(); send({ t: 'hot', k: ['win', 'r'] });
  setTimeout(() => { send({ t: 'text', s: cmd }); setTimeout(() => send({ t: 'key', k: 'enter' }), 250); }, 700);
};
$('shotBtn').onclick = () => {
  if (!lastBitmap) return;
  const c = document.createElement('canvas'); c.width = frameW; c.height = frameH;
  c.getContext('2d').drawImage(lastBitmap, 0, 0);
  c.toBlob(async (blob) => {
    const file = new File([blob], `ekran_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.jpg`, { type: 'image/jpeg' });
    if (navigator.canShare && navigator.canShare({ files: [file] })) { try { await navigator.share({ files: [file] }); } catch (e) {} }
    else { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = file.name; a.click(); }
  }, 'image/jpeg', 0.9);
};

// ---------------- Dosyalar ----------------
function fmtSize(n) { if (n < 1024) return n + ' B'; if (n < 1048576) return (n / 1024).toFixed(0) + ' KB'; if (n < 1073741824) return (n / 1048576).toFixed(1) + ' MB'; return (n / 1073741824).toFixed(2) + ' GB'; }
async function listDir(path) {
  const ul = $('fList'); ul.innerHTML = '<li class="muted">Yükleniyor…</li>';
  try {
    const d = await (await api('/api/files?path=' + encodeURIComponent(path || ''))).json();
    LS.set('ue_dir', d.path);
    $('fPath').textContent = d.path || 'Kısayollar';
    ul.innerHTML = '';
    if (d.parent !== null) ul.appendChild(item('⬆︎', '.. (üst klasör)', '', () => listDir(d.parent)));
    for (const it of d.items) {
      ul.appendChild(it.dir ? item('📁', it.name, '', () => listDir(it.path))
                            : item('📄', it.name, fmtSize(it.size), () => download(it)));
    }
    if (!d.items.length) ul.appendChild(item('', 'Klasör boş', '', null));
  } catch (e) {
    ul.innerHTML = ''; ul.appendChild(item('⚠︎', 'Açılamadı: ' + e.message, '', () => listDir('')));
  }
}
function item(icon, name, size, onclick) {
  const li = document.createElement('li');
  li.innerHTML = `<span>${icon}</span><span class="n"></span><span class="s">${size}</span>`;
  li.querySelector('.n').textContent = name;
  if (onclick) li.onclick = onclick;
  return li;
}
function download(it) {
  const url = `${base}/api/download?t=${encodeURIComponent(pair.token)}&path=${encodeURIComponent(it.path)}`;
  const a = document.createElement('a'); a.href = url; a.target = '_blank'; a.rel = 'noopener'; a.click();
}
$('upInput').onchange = () => {
  const files = Array.from($('upInput').files); if (!files.length) return;
  const fd = new FormData(); files.forEach(f => fd.append('file', f, f.name));
  const xhr = new XMLHttpRequest();
  xhr.open('POST', base + '/api/upload'); xhr.setRequestHeader('X-Token', pair.token);
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) $('upProg').textContent = `Gönderiliyor… %${Math.round(e.loaded * 100 / e.total)}`; };
  xhr.onload = () => {
    if (xhr.status === 200) { const r = JSON.parse(xhr.responseText); $('upProg').textContent = `✓ ${r.saved.length} dosya kaydedildi: ${r.dir}`; listDir(r.dir); }
    else $('upProg').textContent = 'Gönderilemedi: ' + xhr.responseText;
  };
  xhr.onerror = () => { $('upProg').textContent = 'Gönderilemedi (bağlantı hatası)'; };
  xhr.send(fd); $('upInput').value = '';
};

// ---------------- Ayarlar ----------------
function fillMonitors(n) {
  const s = $('sMon'); s.innerHTML = '';
  for (let i = 1; i <= Math.max(1, n); i++) s.add(new Option(`Ekran ${i}`, i));
  if (n > 1) s.add(new Option('Tüm ekranlar', 0));
  if (settings.mon > n) settings.mon = 1;
  s.value = settings.mon;
}
function applySettingsUI() {
  $('sMode').value = settings.mode; $('sQual').value = settings.qual; $('sSpeed').value = settings.speed;
  $('modeLbl').textContent = settings.mode === 'pad' ? 'Touchpad' : 'Dokunmatik';
  $('sBtns').checked = settings.btns;
  $('bRight').classList.toggle('hidden', !settings.btns); // dokunmatik modda tek parmak zaten kaydırır; şerit ekranın sağ kenarını kapatmasın
  for (const id of ['strip', 'hstrip']) $(id).classList.toggle('hidden', !settings.btns || settings.mode !== 'pad');
  $('bLoupe').classList.toggle('hidden', !settings.btns); $('bLoupe').classList.toggle('on', settings.loupe);
  drawLoupe();
  armRight(false);
}
$('sMode').onchange = () => { settings.mode = $('sMode').value; saveSettings(); applySettingsUI(); };
$('sBtns').onchange = () => { settings.btns = $('sBtns').checked; saveSettings(); applySettingsUI(); };
$('sQual').onchange = () => { settings.qual = $('sQual').value; saveSettings(); sendCfg(); };
$('sMon').onchange = () => { settings.mon = +$('sMon').value; saveSettings(); sendCfg(); zoom = 1; layout(); };
$('sSpeed').oninput = () => { settings.speed = +$('sSpeed').value; saveSettings(); };
$('disc').onclick = () => { wantConnected = false; closeSheets(); if (ws) ws.close(); };
$('pcUpd').onclick = () => { if (confirm('PC uygulaması güncellensin mi? Yaklaşık 1 dk bağlantı kesilir.')) { send({ t: 'update' }); closeSheets(); } };
$('appUpd').onclick = async () => {
  try { const regs = await navigator.serviceWorker.getRegistrations(); for (const r of regs) await r.update(); } catch (e) {}
  try { const keys = await caches.keys(); for (const k of keys) await caches.delete(k); } catch (e) {}
  location.reload();
};

// ---------------- Ekran açık kalsın / arka plan ----------------
let wake = null;
async function requestWake() { try { if ('wakeLock' in navigator) wake = await navigator.wakeLock.request('screen'); } catch (e) {} }
function releaseWake() { try { if (wake) wake.release(); } catch (e) {} wake = null; }
document.addEventListener('visibilitychange', () => {
  sendCfg();
  if (!document.hidden) {
    if (!ws || ws.readyState > 1) { if (pair && wantConnected) connect(); }
    else requestWake();
  }
});

// ---------------- Başlat ----------------
function start() {
  applySettingsUI();
  const standalone = window.navigator.standalone || matchMedia('(display-mode: standalone)').matches;
  $('a2hs').classList.toggle('hidden', !!standalone);
  connect();
}
if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});
if (initPair()) start();
