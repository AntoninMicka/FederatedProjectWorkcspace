/* Animované pozadí jedné laboratoře: statický základ hala.png + samostatné GIFy pracovišť.
   <script src="/hala-bg/hala-bg.js" defer></script>
   Volitelně:  data-scale="auto"   zvětšení pixelu: auto, nebo celé číslo
               data-dim="0.6"      ztmavení pod textem, 0–1
               data-x="0.72"       kam na šířku umístit střed haly (0 = vlevo, 1 = vpravo)
   Z kódu stejně jako u hlavního webu: LabBg.set({scale, dim, x}), LabBg.pause(), LabBg.play() */
(() => {
  const W = 544, H = 368;
  const LAYERS = [["s1.gif", 215, 58, 141, 82], ["s2.gif", 349, 116, 155, 94], ["s3.gif", 140, 121, 270, 147], ["s4.gif", 48, 130, 164, 98], ["s5.gif", 207, 199, 89, 95]];
  const me = document.currentScript, base = new URL('.', me.src);
  const o = { scale: me.dataset.scale || 'auto', dim: +(me.dataset.dim ?? 0.6), x: +(me.dataset.x ?? 0.72) };
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = calm.matches;

  const el = (css, tag = 'div') => { const e = document.createElement(tag); e.style.cssText = css; return e; };
  const root = el('position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none;background:#0b0d11');
  root.className = 'lab-bg';
  root.setAttribute('aria-hidden', 'true');
  const room = el('position:absolute;image-rendering:pixelated');
  const veil = el('position:absolute;inset:0;background:#0b0d11');
  root.append(room, veil);

  const floor = s => `url("data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${128 * s}" height="${64 * s}"><path d="M0 ${32 * s}L${64 * s} 0L${128 * s} ${32 * s}L${64 * s} ${64 * s}Z" fill="none" stroke="#1b242d" stroke-width="${s}"/></svg>`)}")`;

  function build() {
    const vw = innerWidth, vh = innerHeight;
    const s = o.scale === 'auto' ? Math.max(2, Math.floor(Math.min(vw / 530, vh / 350))) : +o.scale;
    const w = W * s, h = H * s;
    // na úzkých displejích je hala uprostřed, na širokých posunutá vedle textu
    const free = Math.max(0, vw - w);
    const left = Math.round(free ? free * Math.min(1, Math.max(0, o.x)) : (vw - w) / 2);
    const top = Math.round((vh - h) / 2);
    room.style.left = left + 'px'; room.style.top = top + 'px';
    room.style.width = w + 'px'; room.style.height = h + 'px';
    root.style.backgroundImage = floor(s);
    root.style.backgroundPosition = `${left + w / 2}px ${top + 76 * s}px`;
    veil.style.opacity = o.dim;
    const key = s + '|' + paused;
    if (room.dataset.key === key) return;
    room.dataset.key = key;
    const img = (name, x, y, iw, ih) => {
      const i = el(`position:absolute;left:${x * s}px;top:${y * s}px;width:${iw * s}px;height:${ih * s}px;max-width:none`, 'img');
      i.alt = ''; i.decoding = 'async'; i.src = new URL(name, base); return i;
    };
    room.replaceChildren(img('hala.png', 0, 0, W, H), ...(paused ? [] : LAYERS.map(l => img(...l))));
  }
  function start() {
    document.body.prepend(root);
    build();
    addEventListener('resize', build);
    calm.addEventListener('change', e => { paused = e.matches; build(); });
  }
  window.LabBg = {
    set(p) { Object.assign(o, p); build(); },
    pause() { paused = true; build(); },
    play() { paused = false; build(); },
    get paused() { return paused; }
  };
  document.body ? start() : addEventListener('DOMContentLoaded', start);
})();
