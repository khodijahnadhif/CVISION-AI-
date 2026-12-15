// ============================================================================
// CVision AI — Interactive UI & "Royal Optical Atelier" Luxury Background
// ============================================================================

// 1. Salin email dukungan
document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-copy-email]");
  if (!btn) return;
  const email = btn.getAttribute("data-copy-email");
  try { await navigator.clipboard.writeText(email); }
  catch {
    const ta = document.createElement("textarea");
    ta.value = email; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); document.body.removeChild(ta);
  }
  const orig = btn.textContent;
  btn.textContent = "✓ Email Disalin";
  setTimeout(() => { btn.textContent = orig; }, 2400);
});

// 2. Expandable match card
document.addEventListener("click", (e) => {
  const head = e.target.closest("[data-toggle-match]");
  if (!head) return;
  if (e.target.closest("form,button,a")) return;
  head.closest(".match-card")?.classList.toggle("open");
});

// 3. Toggle password visibility
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-toggle-pw]");
  if (!btn) return;
  const input = document.getElementById(btn.getAttribute("data-toggle-pw"));
  if (!input) return;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  btn.textContent = show ? "Sembunyikan" : "Lihat";
});

// 4. Client-side category / status filter pills (Template gallery & Company list)
document.addEventListener("click", (e) => {
  const pill = e.target.closest("[data-filter-val]");
  if (!pill) return;
  const group = pill.getAttribute("data-filter-group");
  const val = pill.getAttribute("data-filter-val");
  document.querySelectorAll(`[data-filter-group="${group}"]`).forEach(b => b.classList.toggle("active", b === pill));
  document.querySelectorAll(`[data-filter-item="${group}"]`).forEach(el => {
    const itemVal = el.getAttribute("data-cat");
    el.style.display = (val === "semua" || itemVal === val) ? "" : "none";
  });
});

// 5. Animated number count-up & Royal Optical Atelier Background Engine
document.addEventListener("DOMContentLoaded", () => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (!reduceMotion) {
    document.querySelectorAll("[data-count]").forEach((el) => {
      const target = parseInt(el.getAttribute("data-count"), 10);
      if (isNaN(target) || target <= 0) return;
      const start = performance.now();
      const dur = 950;
      const step = (now) => {
        const p = Math.min(1, (now - start) / dur);
        const eased = 1 - Math.pow(1 - p, 3);
        el.textContent = Math.round(target * eased);
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  initRoyalOpticalBackground(reduceMotion);
});

function initRoyalOpticalBackground(reduceMotion) {
  if (document.querySelector(".lux-bg-canvas")) return;
  const canvas = document.createElement("canvas");
  canvas.className = "lux-bg-canvas";
  canvas.setAttribute("aria-hidden", "true");
  document.body.prepend(canvas);

  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  let w = 0, h = 0, dpr = 1;
  const mouse = { x: -9999, y: -9999, active: false };

  window.addEventListener("mousemove", (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
    mouse.active = true;
  }, { passive: true });
  window.addEventListener("mouseleave", () => { mouse.active = false; });

  const resize = () => {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = window.innerWidth;
    h = window.innerHeight;
    canvas.width = Math.floor(w * dpr);
    canvas.height = Math.floor(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  resize();
  window.addEventListener("resize", resize);

  // Palette: Royal Burgundy (#421920), Antique Champagne Gold (#B8894A), Optical Indigo (#5C69A3), Emerald-Lime (#74C926)
  const PALETTE = [
    { fill: "rgba(66, 25, 32, 0.42)", ring: "rgba(66, 25, 32, 0.2)" },
    { fill: "rgba(184, 137, 74, 0.55)", ring: "rgba(184, 137, 74, 0.26)" },
    { fill: "rgba(92, 105, 163, 0.46)", ring: "rgba(92, 105, 163, 0.22)" },
    { fill: "rgba(116, 201, 38, 0.45)", ring: "rgba(116, 201, 38, 0.22)" }
  ];

  // Precision Constellation Nodes
  const NODE_COUNT = Math.min(54, Math.max(32, Math.floor((w * h) / 26000)));
  const nodes = Array.from({ length: NODE_COUNT }, (_, i) => ({
    x: Math.random() * w,
    y: Math.random() * h,
    vx: (Math.random() - 0.5) * 0.48,
    vy: (Math.random() - 0.5) * 0.48,
    r: 2 + (i % 3) * 1.15,
    kind: i % 3, // 0: diamond, 1: double-ring, 2: cross-star
    col: PALETTE[i % PALETTE.length],
    phase: Math.random() * Math.PI * 2
  }));

  // Floating Translucent Executive Dossiers / CV Folios
  const LABELS = ["CV · ATS", "RUBRIK AI", "GEMINI", "VERIFIED", "SKOR 94", "OPTICAL", "DOSSIER", "PRIVAT"];
  const FOLIO_COUNT = Math.min(11, Math.max(6, Math.floor(w / 170)));
  const folios = Array.from({ length: FOLIO_COUNT }, (_, i) => ({
    x: (w / FOLIO_COUNT) * i + Math.random() * 90,
    y: Math.random() * h,
    vy: -(0.22 + Math.random() * 0.28),
    vx: (Math.random() - 0.5) * 0.18,
    w: 54 + (i % 3) * 10,
    h: 70 + (i % 3) * 13,
    rot: (Math.random() - 0.5) * 0.28,
    rotSpeed: (Math.random() - 0.5) * 0.0022,
    scan: Math.random(),
    scanDir: 1,
    label: LABELS[i % LABELS.length],
    alpha: 0.24 + (i % 3) * 0.07
  }));

  function drawAstrolabe(cx, cy, radius, angle) {
    ctx.save();
    ctx.translate(cx, cy);

    // Outer champagne ring
    ctx.strokeStyle = "rgba(184, 137, 74, 0.22)";
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.arc(0, 0, radius, 0, Math.PI * 2);
    ctx.stroke();

    // Rotating degree ticks
    ctx.save();
    ctx.rotate(angle);
    const ticks = 36;
    for (let i = 0; i < ticks; i++) {
      const a = (i / ticks) * Math.PI * 2;
      const major = i % 3 === 0;
      const r1 = radius - (major ? 11 : 6);
      ctx.strokeStyle = major ? "rgba(66, 25, 32, 0.22)" : "rgba(184, 137, 74, 0.2)";
      ctx.lineWidth = major ? 1.2 : 0.8;
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
      ctx.lineTo(Math.cos(a) * radius, Math.sin(a) * radius);
      ctx.stroke();
    }
    // Orbital golden diamond marker
    ctx.fillStyle = "rgba(184, 137, 74, 0.55)";
    ctx.beginPath();
    ctx.moveTo(radius, -5);
    ctx.lineTo(radius + 5, 0);
    ctx.lineTo(radius, 5);
    ctx.lineTo(radius - 5, 0);
    ctx.closePath();
    ctx.fill();
    ctx.restore();

    // Counter-rotating inner dashed optical ring
    ctx.save();
    ctx.rotate(-angle * 1.4);
    ctx.setLineDash([7, 7]);
    ctx.strokeStyle = "rgba(92, 105, 163, 0.22)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(0, 0, radius * 0.72, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // Inner burgundy hairline & crosshairs
    ctx.strokeStyle = "rgba(66, 25, 32, 0.12)";
    ctx.lineWidth = 0.85;
    ctx.beginPath();
    ctx.arc(0, 0, radius * 0.44, 0, Math.PI * 2);
    ctx.moveTo(-radius * 0.52, 0);
    ctx.lineTo(radius * 0.52, 0);
    ctx.moveTo(0, -radius * 0.52);
    ctx.lineTo(0, radius * 0.52);
    ctx.stroke();

    ctx.restore();
  }

  function drawRoundedRect(x, y, rw, rh, rad) {
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + rw - rad, y);
    ctx.quadraticCurveTo(x + rw, y, x + rw, y + rad);
    ctx.lineTo(x + rw, y + rh - rad);
    ctx.quadraticCurveTo(x + rw, y + rh, x + rw - rad, y + rh);
    ctx.lineTo(x + rad, y + rh);
    ctx.quadraticCurveTo(x, y + rh, x, y + rh - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
  }

  function drawFolio(f) {
    ctx.save();
    ctx.translate(f.x, f.y);
    ctx.rotate(f.rot);
    ctx.globalAlpha = f.alpha;

    const hw = -f.w / 2, hh = -f.h / 2;
    // Card glass fill
    drawRoundedRect(hw, hh, f.w, f.h, 9);
    ctx.fillStyle = "rgba(255, 253, 249, 0.88)";
    ctx.fill();
    ctx.lineWidth = 1.1;
    ctx.strokeStyle = "rgba(184, 137, 74, 0.65)";
    ctx.stroke();

    // Royal burgundy top seal bar
    drawRoundedRect(hw + 7, hh + 8, f.w * 0.58, 9, 3);
    ctx.fillStyle = "rgba(66, 25, 32, 0.75)";
    ctx.fill();

    // Micro label
    ctx.fillStyle = "rgba(184, 137, 74, 0.95)";
    ctx.font = "700 6.5px 'Plus Jakarta Sans', sans-serif";
    ctx.fillText(f.label, hw + 7, hh + 26);

    // Simulated formal CV text lines
    const lines = [0.76, 0.62, 0.72, 0.5];
    lines.forEach((ratio, idx) => {
      const ly = hh + 33 + idx * 8;
      if (ly < hh + f.h - 10) {
        drawRoundedRect(hw + 7, ly, (f.w - 14) * ratio, 3.2, 1.5);
        ctx.fillStyle = idx === 1 ? "rgba(92, 105, 163, 0.48)" : "rgba(66, 25, 32, 0.28)";
        ctx.fill();
      }
    });

    // Sliding optical lime-gold scan beam inside folio
    const sy = hh + 10 + f.scan * (f.h - 20);
    ctx.strokeStyle = "rgba(116, 201, 38, 0.85)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(hw + 4, sy);
    ctx.lineTo(hw + f.w - 4, sy);
    ctx.stroke();

    ctx.restore();
  }

  let tick = 0;
  function render() {
    ctx.clearRect(0, 0, w, h);
    tick += 0.0045;

    // Layer 1: Precision Horology / Astrolabe Dials
    drawAstrolabe(w * 0.88, h * 0.18, Math.min(w, h) * 0.24, tick * 0.6);
    drawAstrolabe(w * 0.14, h * 0.82, Math.min(w, h) * 0.21, -tick * 0.5);
    if (w > 900) {
      drawAstrolabe(w * 0.54, h * 0.5, Math.min(w, h) * 0.16, tick * 0.38);
    }

    // Layer 2: Floating Executive Folios
    for (const f of folios) {
      if (!reduceMotion) {
        f.y += f.vy;
        f.x += f.vx;
        f.rot += f.rotSpeed;
        f.scan += 0.009 * f.scanDir;
        if (f.scan > 1 || f.scan < 0) f.scanDir *= -1;
        if (f.y < -f.h) { f.y = h + f.h; f.x = Math.random() * w; }
        if (f.x < -f.w) f.x = w + f.w;
        if (f.x > w + f.w) f.x = -f.w;
      }
      drawFolio(f);
    }

    // Layer 3: Constellation Silk Hairlines & Geometric Nodes
    const maxDist = 175;
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      if (!reduceMotion) {
        a.x += a.vx;
        a.y += a.vy;
        if (a.x < 0 || a.x > w) a.vx *= -1;
        if (a.y < 0 || a.y > h) a.vy *= -1;
      }

      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j];
        const dx = a.x - b.x, dy = a.y - b.y;
        const d = Math.hypot(dx, dy);
        if (d < maxDist) {
          const alpha = (1 - d / maxDist) * 0.26;
          ctx.strokeStyle = (i + j) % 2 === 0
            ? `rgba(184, 137, 74, ${alpha.toFixed(3)})`
            : `rgba(66, 25, 32, ${(alpha * 0.85).toFixed(3)})`;
          ctx.lineWidth = 0.9;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.stroke();
        }
      }

      // Subtle interactive silk thread to cursor
      if (mouse.active) {
        const md = Math.hypot(a.x - mouse.x, a.y - mouse.y);
        if (md < 210) {
          const mAlpha = (1 - md / 210) * 0.34;
          ctx.strokeStyle = `rgba(184, 137, 74, ${mAlpha.toFixed(3)})`;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(mouse.x, mouse.y);
          ctx.stroke();
        }
      }

      // Draw precision node
      ctx.save();
      ctx.translate(a.x, a.y);
      const pulse = 1 + Math.sin(tick * 5 + a.phase) * 0.18;
      if (a.kind === 0) {
        // Luxury Diamond Node
        const s = a.r * 1.45 * pulse;
        ctx.fillStyle = a.col.fill;
        ctx.beginPath();
        ctx.moveTo(0, -s); ctx.lineTo(s, 0); ctx.lineTo(0, s); ctx.lineTo(-s, 0);
        ctx.closePath();
        ctx.fill();
      } else if (a.kind === 1) {
        // Double Optical Ring Node
        ctx.fillStyle = a.col.fill;
        ctx.beginPath();
        ctx.arc(0, 0, a.r * 0.85, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = a.col.ring;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(0, 0, a.r * 2.3 * pulse, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        // Fine Architectural Crosshair Star
        const c = a.r * 1.7 * pulse;
        ctx.strokeStyle = a.col.fill;
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.moveTo(-c, 0); ctx.lineTo(c, 0);
        ctx.moveTo(0, -c); ctx.lineTo(0, c);
        ctx.stroke();
      }
      ctx.restore();
    }

    if (!reduceMotion && !document.hidden) {
      requestAnimationFrame(render);
    }
  }

  render();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !reduceMotion) requestAnimationFrame(render);
  });
}
