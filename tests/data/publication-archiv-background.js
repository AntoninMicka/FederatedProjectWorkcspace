/* Animované izometrické pozadí „osobní archiv“.
   <script src="/archiv-bg/archiv-bg.js" defer></script>
   Volitelně:  data-scale="2"      zvětšení pixelu (celé číslo)
               data-dim="0.74"     ztmavení pod textem, 0–1
               data-parallax="0.2" posun při scrollu, 0 = pevné pozadí
   Z kódu: ArchivBg.set({scale, dim, parallax}), ArchivBg.pause(), ArchivBg.play()  */
(() => {
  const COLS = 4, ROWS = 5, W = 256, H = 128;
  const me = document.currentScript;
  const base = new URL('.', me.src);
  const o = { scale: +(me.dataset.scale || 2), dim: +(me.dataset.dim ?? 0.74), parallax: +(me.dataset.parallax ?? 0.2) };
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = calm.matches;

  const root = document.createElement('div');
  root.className = 'archiv-bg';
  root.setAttribute('aria-hidden', 'true');
  root.style.cssText = 'position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none;background:#0b0d11';
  const grid = document.createElement('div');
  grid.style.cssText = 'position:absolute;left:0;top:0;display:grid;image-rendering:pixelated;will-change:transform';
  const veil = document.createElement('div');
  veil.style.cssText = 'position:absolute;inset:0;background:#0b0d11';
  root.append(grid, veil);

  function scroll() {
    const period = ROWS * H * o.scale;
    const y = Math.round((scrollY * o.parallax) % period);
    grid.style.transform = `translate3d(0,${-y}px,0)`;
  }
  function build() {
    const w = W * o.scale, h = H * o.scale;
    const nx = Math.ceil(innerWidth / w);
    const ny = Math.ceil(innerHeight / h) + (o.parallax ? ROWS : 0);
    veil.style.opacity = o.dim;
    const key = [nx, ny, o.scale, paused].join();
    if (grid.dataset.key !== key) {
      grid.dataset.key = key;
      grid.style.width = nx * w + 'px';
      grid.style.height = ny * h + 'px';
      if (paused) {
        grid.replaceChildren();
        grid.style.background = `url("${new URL('archiv-static.png', base)}") 0 0 / ${COLS * w}px ${ROWS * h}px`;
      } else {
        grid.style.background = 'none';
        grid.style.gridTemplateColumns = `repeat(${nx}, ${w}px)`;
        const tiles = [];
        for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) {
          const i = new Image(w, h);
          i.alt = ''; i.decoding = 'async'; i.style.display = 'block';
          i.src = new URL(`tiles/r${y % ROWS + 1}c${x % COLS + 1}.gif`, base);
          tiles.push(i);
        }
        grid.replaceChildren(...tiles);
      }
    }
    scroll();
  }
  function start() {
    document.body.prepend(root);
    build();
    addEventListener('resize', build);
    addEventListener('scroll', scroll, { passive: true });
    calm.addEventListener('change', e => { paused = e.matches; build(); });
  }
  window.ArchivBg = {
    set(p) { Object.assign(o, p); build(); },
    pause() { paused = true; build(); },
    play() { paused = false; build(); },
    get paused() { return paused; }
  };
  document.body ? start() : addEventListener('DOMContentLoaded', start);
})();
