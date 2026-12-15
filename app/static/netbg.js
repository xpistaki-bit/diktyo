'use strict';
/* Animierter Hintergrund der Anmeldeseite: Netz aus leuchtenden Knoten, die langsam treiben und sich verbinden, ein
   Datenstrom als Band aus Lichtpunkten und angedeutete Serverschränke links und rechts. Eigener Code auf <canvas>
   (keine Bibliothek, kein Nachladen). Bei „Bewegung reduzieren“ im System bleibt das Bild stehen. */
function netBg(cv) {
  const ctx = cv.getContext('2d');
  if (!ctx) return;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let W = 0, H = 0, dpr = 1, nodes = [], stream = [], racks = [], mouse = null, last = 0;
  const rnd = (a, b) => a + Math.random() * (b - a);

  function size() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    W = cv.clientWidth; H = cv.clientHeight;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.round(Math.min(150, Math.max(45, W * H / 11000)));
    nodes = Array.from({ length: n }, () => ({ x: rnd(0, W), y: rnd(H * .12, H * .92), vx: rnd(-.18, .18), vy: rnd(-.12, .12),
      r: rnd(1.2, 2.8), hue: Math.random() < .16 ? 265 : rnd(178, 192), ph: rnd(0, 6.3) }));
    stream = Array.from({ length: Math.round(W / 1.6) }, () => ({ u: Math.random(), o: rnd(-1, 1) * Math.random(), s: rnd(.0005, .0016), a: rnd(.35, 1), z: rnd(1, 2.4) }));
    racks = [];
    for (const side of [0, 1]) for (let i = 0; i < 4; i++) {
      const w = W * (.07 - i * .012), x = side ? W - (i * W * .075) - w : i * W * .075, top = H * (.12 + i * .07), bot = H * (.86 - i * .04);
      racks.push({ x, w, top, bot, a: .5 - i * .1, leds: Array.from({ length: 14 - i * 2 }, () => ({ y: rnd(top + 8, bot - 8), x: rnd(.15, .85), p: rnd(0, 6.3) })) });
    }
  }

  function bg() {
    const g = ctx.createRadialGradient(W * .62, H * .42, 0, W * .55, H * .5, Math.max(W, H) * .8);
    g.addColorStop(0, '#0a2f55'); g.addColorStop(.4, '#071c38'); g.addColorStop(1, '#020812');
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // Boden: Gitter in Fluchtperspektive
    ctx.strokeStyle = 'rgba(90,200,255,.06)'; ctx.lineWidth = 1;
    const hz = H * .7;
    for (let i = -12; i <= 12; i++) { ctx.beginPath(); ctx.moveTo(W / 2 + i * W * .02, hz); ctx.lineTo(W / 2 + i * W * .16, H); ctx.stroke(); }
    for (let k = 0; k < 7; k++) { const y = hz + (H - hz) * (k / 7) ** 1.7; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
  }

  function drawRacks(t) {
    for (const r of racks) {
      ctx.fillStyle = `rgba(8,22,40,${r.a})`; ctx.fillRect(r.x, r.top, r.w, r.bot - r.top);
      ctx.strokeStyle = `rgba(80,170,230,${r.a * .25})`; ctx.strokeRect(r.x + .5, r.top + .5, r.w - 1, r.bot - r.top - 1);
      for (let y = r.top + 10; y < r.bot - 6; y += 9) { ctx.fillStyle = `rgba(60,120,170,${r.a * .12})`; ctx.fillRect(r.x + 4, y, r.w - 8, 4); }
      for (const l of r.leds) {
        const on = .35 + .65 * (0.5 + 0.5 * Math.sin(t * .002 + l.p));
        ctx.fillStyle = `rgba(110,230,255,${r.a * on})`; ctx.fillRect(r.x + r.w * l.x, l.y, 2, 2);
      }
    }
  }

  const wave = (u, t, k) => H * .52 + Math.sin(u * 6.2 + t * .0004 + k) * H * .07 + Math.sin(u * 13 + 1 + k * 2) * H * .02;
  function drawStream(t) {
    // leuchtende Fasern des Datenstroms
    for (let k = 0; k < 5; k++) {
      const off = (k - 2) * H * .012;
      ctx.beginPath();
      for (let x = 0; x <= W; x += 8) { const u = x / W; ctx.lineTo(x, wave(u, t, k * .18) + off * (1 + Math.sin(u * 9 + t * .0007))); }
      const g = ctx.createLinearGradient(0, 0, W, 0);
      g.addColorStop(0, 'rgba(90,220,255,0)'); g.addColorStop(.3, `rgba(90,220,255,${.10 + k % 2 * .06})`); g.addColorStop(.55, `rgba(150,240,255,${.22 + k % 2 * .08})`);
      g.addColorStop(.85, `rgba(140,120,255,${.10})`); g.addColorStop(1, 'rgba(140,120,255,0)');
      ctx.strokeStyle = g; ctx.lineWidth = k === 2 ? 1.6 : 1; ctx.stroke();
    }
    for (const p of stream) {
      if (!still) p.u = (p.u + p.s) % 1;
      const x = p.u * W, y = wave(p.u, t, 0) + p.o * H * .045 * (1 + Math.sin(p.u * 9 + t * .0007));
      ctx.fillStyle = `rgba(140,240,255,${p.a * (0.25 + 0.75 * Math.sin(p.u * Math.PI))})`;
      ctx.fillRect(x, y, p.z, p.z);
    }
  }

  function frame(t) {
    if (!document.body.contains(cv)) { window.removeEventListener('resize', onResize); return; }  // Anmeldung verlassen: Schleife endet
    const dt = Math.min(50, t - (last || t)); last = t;
    bg(); drawRacks(t); drawStream(t);
    const link = Math.min(170, Math.max(110, W / 10));
    for (const n of nodes) {
      if (!still) {
        n.x += n.vx * dt * .06; n.y += n.vy * dt * .06;
        if (n.x < -20) n.x = W + 20; else if (n.x > W + 20) n.x = -20;
        if (n.y < H * .08 || n.y > H * .95) n.vy *= -1;
        if (mouse) { const dx = mouse.x - n.x, dy = mouse.y - n.y, d = Math.hypot(dx, dy); if (d < 180 && d > 1) { n.x += dx / d * .25; n.y += dy / d * .25; } }
      }
    }
    ctx.lineWidth = 1;
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j], d = Math.hypot(a.x - b.x, a.y - b.y);
      if (d < link) { ctx.strokeStyle = `rgba(100,220,255,${(1 - d / link) * .42})`; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); }
    }
    for (const n of nodes) {
      const pulse = .6 + .4 * Math.sin(t * .0015 + n.ph);
      const g = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, n.r * 6);
      g.addColorStop(0, `hsla(${n.hue},100%,75%,${.55 * pulse})`); g.addColorStop(1, `hsla(${n.hue},100%,60%,0)`);
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(n.x, n.y, n.r * 6, 0, 6.3); ctx.fill();
      ctx.fillStyle = `hsla(${n.hue},100%,85%,${.75 + .25 * pulse})`; ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, 6.3); ctx.fill();
    }
    if (!still) requestAnimationFrame(frame);
  }

  const onResize = () => { size(); if (still) frame(performance.now()); };
  size();
  window.addEventListener('resize', onResize);
  cv.parentElement.addEventListener('pointermove', ev => { const b = cv.getBoundingClientRect(); mouse = { x: ev.clientX - b.left, y: ev.clientY - b.top }; });
  cv.parentElement.addEventListener('pointerleave', () => { mouse = null; });
  requestAnimationFrame(frame);
}
