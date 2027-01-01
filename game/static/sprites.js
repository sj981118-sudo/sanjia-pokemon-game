// Pixel-art sprite & tile renderer (Pokémon GBA/DS inspired)

let MON74_ATLAS = null;
const MON74_IMG = new Image();
let MON74_READY = false;
MON74_IMG.onload = () => { MON74_READY = true; };
MON74_IMG.src = '/static/all_74_monsters_actions_gamesheet.webp';
if (typeof fetch === 'function') {
  fetch('/static/all_74_monsters_actions_atlas.json')
    .then(r => r.json())
    .then(d => {
      MON74_ATLAS = {};
      (d.monsters || []).forEach(m => { MON74_ATLAS[m.id] = m; });
    })
    .catch(() => {});
}

const SPRITE_PALETTES = {
  // Flame Fox family
  flame: {
    1: { main: '#f97316', light: '#fdba74', dark: '#c2410c', accent: '#fde047', eye: '#1e293b' },
    2: { main: '#ef4444', light: '#fca5a5', dark: '#991b1b', accent: '#facc15', eye: '#1e293b' },
    3: { main: '#dc2626', light: '#fef08a', dark: '#7f1d1d', accent: '#f59e0b', eye: '#0f172a' },
  },
  // Aqua Turtle family
  aqua: {
    1: { main: '#38bdf8', light: '#bae6fd', dark: '#0284c7', accent: '#fde68a', eye: '#1e293b' },
    2: { main: '#2563eb', light: '#93c5fd', dark: '#1e3a8a', accent: '#67e8f9', eye: '#1e293b' },
    3: { main: '#1d4ed8', light: '#a5f3fc', dark: '#172554', accent: '#facc15', eye: '#0f172a' },
  },
  // Leaf Dragon family
  leaf: {
    1: { main: '#4ade80', light: '#bbf7d0', dark: '#15803d', accent: '#fde047', eye: '#1e293b' },
    2: { main: '#22c55e', light: '#86efac', dark: '#166534', accent: '#f97316', eye: '#1e293b' },
    3: { main: '#10b981', light: '#a7f3d0', dark: '#064e3b', accent: '#fbbf24', eye: '#0f172a' },
  },
  // Spark Chu family
  spark: {
    1: { main: '#facc15', light: '#fef08a', dark: '#ca8a04', accent: '#ef4444', eye: '#1e293b' },
    2: { main: '#eab308', light: '#fef9c3', dark: '#a16207', accent: '#38bdf8', eye: '#1e293b' },
    3: { main: '#f59e0b', light: '#fef08a', dark: '#92400e', accent: '#60a5fa', eye: '#0f172a' },
  },
  // Ice Bird (急凍鳥)
  ice: {
    1: { main: '#7dd3fc', light: '#e0f2fe', dark: '#0284c7', accent: '#facc15', eye: '#0f172a' },
    2: { main: '#38bdf8', light: '#bae6fd', dark: '#0369a1', accent: '#fef08a', eye: '#0f172a' },
    3: { main: '#0ea5e9', light: '#e0f2fe', dark: '#1e3a8a', accent: '#a5f3fc', eye: '#0f172a' },
  },
  // Ocean Whale (深海鯨魚)
  ocean: {
    1: { main: '#3b82f6', light: '#dbeafe', dark: '#1d4ed8', accent: '#67e8f9', eye: '#0f172a' },
    2: { main: '#0284c7', light: '#bae6fd', dark: '#1e3a8a', accent: '#f472b6', eye: '#0f172a' },
    3: { main: '#1e40af', light: '#93c5fd', dark: '#0f172a', accent: '#22d3ee', eye: '#0f172a' },
  },
  // Bug Beetle (獨角仙昆蟲)
  bug: {
    1: { main: '#84cc16', light: '#d9f99d', dark: '#3f6212', accent: '#facc15', eye: '#0f172a' },
    2: { main: '#65a30d', light: '#bef264', dark: '#365314', accent: '#38bdf8', eye: '#0f172a' },
    3: { main: '#eab308', light: '#fef08a', dark: '#713f12', accent: '#ef4444', eye: '#0f172a' },
  },
  // Rock Golem (岩石巨像)
  rock: {
    1: { main: '#a8a29e', light: '#e7e5e4', dark: '#57534e', accent: '#38bdf8', eye: '#0f172a' },
    2: { main: '#78716c', light: '#d6d3d1', dark: '#44403c', accent: '#22d3ee', eye: '#ef4444' },
    3: { main: '#57534e', light: '#a8a29e', dark: '#292524', accent: '#67e8f9', eye: '#facc15' },
  },
};

function px(ctx, x, y, w, h, color, scale = 1) {
  ctx.fillStyle = color;
  ctx.fillRect(Math.round(x * scale), Math.round(y * scale), Math.round(w * scale), Math.round(h * scale));
}

// 32x32 micro-pixel helper (0.5-unit blocks = 4x finer pixel blocks!)
function mp(ctx, x, y, w, h, color, s) {
  ctx.fillStyle = color;
  ctx.fillRect(Math.round(x * s), Math.round(y * s), Math.max(1, Math.round(w * s)), Math.max(1, Math.round(h * s)));
}

// Crisp 16-bit pixel outline helper with soft natural charcoal-slate border
function pxBox(ctx, x, y, w, h, fill, outline = '#334155', s = 1) {
  const soft = outline === '#0f172a' ? '#334155' : outline;
  px(ctx, x - 0.5, y - 0.5, w + 1, h + 1, soft, s);
  px(ctx, x, y, w, h, fill, s);
}

export function drawPetSprite(ctx, spriteId, cx, cy, size = 64, flip = false, bob = 0, equipped = [], dir = 'down', opts = {}) {
  ctx.save();
  ctx.translate(cx, cy + bob);
  const [family, stageStr] = (spriteId || '').split('_');
  const isMon74 = family === 'mon';
  const isBack = dir === 'up' || (isMon74 && dir === 'back_right');
  const isSide = !isMon74 && dir === 'back_right';
  if (isSide) {
    // Upright side-profile compression (no tilt/skew) facing toward the right-hand enemy
    ctx.scale(0.86, 1);
  }
  const effectiveFlip = isMon74 ? false : (dir === 'right' ? !flip : flip);
  if (effectiveFlip) ctx.scale(-1, 1);
  const s = size / 16; // 16x16 pixel grid
  const ox = -8;
  const oy = -8;

  const stage = parseInt(stageStr || '1', 10);
  const pal = (SPRITE_PALETTES[family] && SPRITE_PALETTES[family][stage]) || {
    main: '#a855f7', light: '#e9d5ff', dark: '#6b21a8', accent: '#fde047', eye: '#0f172a'
  };

  // Shadow
  ctx.fillStyle = 'rgba(0,0,0,0.22)';
  ctx.beginPath();
  ctx.ellipse(0, 7 * s, 5.5 * s, 1.8 * s, 0, 0, Math.PI * 2);
  ctx.fill();

  // Back layer for Special Costumes (wings, thrusters, capes, auras)
  if (Array.isArray(equipped) && equipped.length > 0) {
    if (isMon74) {
      // Clean non-occluding back wings, magic rings & outer auras tailored for 104x74 GBA sprites
      const tPulse = Math.sin(Date.now() / 260) * 0.4;
      if (equipped.includes('costume_mecha')) {
        ctx.strokeStyle = 'rgba(56, 189, 248, 0.75)'; ctx.lineWidth = Math.max(1.5, 0.35 * s);
        ctx.beginPath(); ctx.ellipse(0, 6.2 * s, 7.6 * s, 2.3 * s, 0, 0, Math.PI * 2); ctx.stroke();
        pxBox(ctx, ox - 2, oy + 4, 3, 7, '#475569', '#0f172a', s);
        pxBox(ctx, ox + 15, oy + 4, 3, 7, '#475569', '#0f172a', s);
        px(ctx, ox - 1.5, oy + 11, 2, 2.5 + tPulse, '#38bdf8', s);
        px(ctx, ox + 15.5, oy + 11, 2, 2.5 + tPulse, '#38bdf8', s);
      }
      if (equipped.includes('costume_angel')) {
        ctx.fillStyle = 'rgba(254, 240, 138, 0.22)';
        ctx.beginPath(); ctx.arc(0, 0, 9.6 * s, 0, Math.PI * 2); ctx.fill();
        // Graceful wide spread feathered wings behind the monster
        px(ctx, ox - 3, oy + 2, 5, 2, '#ffffff', s);
        px(ctx, ox - 2, oy + 4, 5, 3, '#f8fafc', s);
        px(ctx, ox - 1, oy + 7, 4, 2, '#bae6fd', s);
        px(ctx, ox + 14, oy + 2, 5, 2, '#ffffff', s);
        px(ctx, ox + 13, oy + 4, 5, 3, '#f8fafc', s);
        px(ctx, ox + 13, oy + 7, 4, 2, '#bae6fd', s);
        px(ctx, ox - 3, oy + 2, 1.2, 1.2, '#facc15', s);
        px(ctx, ox + 17.8, oy + 2, 1.2, 1.2, '#facc15', s);
      }
      if (equipped.includes('costume_infernal')) {
        ctx.fillStyle = 'rgba(220, 38, 38, 0.2)';
        ctx.beginPath(); ctx.arc(0, 0, 9.2 * s, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = 'rgba(249, 115, 22, 0.8)'; ctx.lineWidth = Math.max(1.5, 0.35 * s);
        ctx.beginPath(); ctx.ellipse(0, 6.2 * s, 7.6 * s, 2.3 * s, 0, 0, Math.PI * 2); ctx.stroke();
        px(ctx, ox - 3, oy + 2, 5, 2, '#7f1d1d', s);
        px(ctx, ox - 2, oy + 4, 5, 4, '#991b1b', s);
        px(ctx, ox - 1, oy + 7, 2.5, 3, '#f97316', s);
        px(ctx, ox + 14, oy + 2, 5, 2, '#7f1d1d', s);
        px(ctx, ox + 13, oy + 4, 5, 4, '#991b1b', s);
        px(ctx, ox + 14.5, oy + 7, 2.5, 3, '#f97316', s);
      }
      if (equipped.includes('costume_cosmic')) {
        ctx.fillStyle = 'rgba(139, 92, 246, 0.24)';
        ctx.beginPath(); ctx.arc(0, 0, 9.8 * s, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = 'rgba(192, 132, 252, 0.85)'; ctx.lineWidth = Math.max(1.5, 0.35 * s);
        ctx.beginPath(); ctx.ellipse(0, 6.2 * s, 7.8 * s, 2.4 * s, 0, 0, Math.PI * 2); ctx.stroke();
      }
      if (equipped.includes('costume_dragon')) {
        ctx.fillStyle = 'rgba(250, 204, 21, 0.24)';
        ctx.beginPath(); ctx.arc(0, 0, 10 * s, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = 'rgba(250, 204, 21, 0.85)'; ctx.lineWidth = Math.max(1.5, 0.35 * s);
        ctx.beginPath(); ctx.ellipse(0, 6.2 * s, 7.8 * s, 2.4 * s, 0, 0, Math.PI * 2); ctx.stroke();
        px(ctx, ox - 3.5, oy + 1, 5.5, 2.2, '#eab308', s);
        px(ctx, ox - 2.5, oy + 3.2, 4.5, 4, '#ca8a04', s);
        px(ctx, ox - 1.5, oy + 6, 3.5, 3, '#fde047', s);
        px(ctx, ox + 14, oy + 1, 5.5, 2.2, '#eab308', s);
        px(ctx, ox + 14, oy + 3.2, 4.5, 4, '#ca8a04', s);
        px(ctx, ox + 14, oy + 6, 3.5, 3, '#fde047', s);
      }
    } else {
      if (equipped.includes('costume_mecha')) {
        pxBox(ctx, ox + 1, oy + 6, 3, 6, '#64748b', '#0f172a', s);
        pxBox(ctx, ox + 12, oy + 6, 3, 6, '#64748b', '#0f172a', s);
        px(ctx, ox + 1, oy + 12, 2, 2, '#38bdf8', s);
        px(ctx, ox + 13, oy + 12, 2, 2, '#38bdf8', s);
      }
      if (equipped.includes('costume_angel')) {
        ctx.fillStyle = 'rgba(254, 240, 138, 0.22)';
        ctx.beginPath(); ctx.arc(0, 0, 9.2 * s, 0, Math.PI * 2); ctx.fill();
        px(ctx, ox - 1, oy + 4, 4, 2, '#ffffff', s);
        px(ctx, ox + 0, oy + 6, 4, 3, '#f8fafc', s);
        px(ctx, ox + 1, oy + 9, 3, 2, '#bae6fd', s);
        px(ctx, ox + 13, oy + 4, 4, 2, '#ffffff', s);
        px(ctx, ox + 12, oy + 6, 4, 3, '#f8fafc', s);
        px(ctx, ox + 12, oy + 9, 3, 2, '#bae6fd', s);
        px(ctx, ox - 1, oy + 4, 1, 1, '#facc15', s);
        px(ctx, ox + 16, oy + 4, 1, 1, '#facc15', s);
      }
      if (equipped.includes('costume_infernal')) {
        ctx.fillStyle = 'rgba(220, 38, 38, 0.2)';
        ctx.beginPath(); ctx.arc(0, 0, 8.8 * s, 0, Math.PI * 2); ctx.fill();
        px(ctx, ox - 1, oy + 4, 4, 2, '#7f1d1d', s);
        px(ctx, ox + 0, oy + 6, 4, 4, '#991b1b', s);
        px(ctx, ox + 1, oy + 8, 2, 3, '#f97316', s);
        px(ctx, ox + 13, oy + 4, 4, 2, '#7f1d1d', s);
        px(ctx, ox + 12, oy + 6, 4, 4, '#991b1b', s);
        px(ctx, ox + 13, oy + 8, 2, 3, '#f97316', s);
      }
      if (equipped.includes('costume_cosmic')) {
        ctx.fillStyle = 'rgba(139, 92, 246, 0.25)';
        ctx.beginPath(); ctx.arc(0, 0, 9.2 * s, 0, Math.PI * 2); ctx.fill();
        px(ctx, ox + 1, oy + 7, 14, 7, '#4c1d95', s);
        px(ctx, ox + 2, oy + 8, 12, 5, '#6d28d9', s);
        px(ctx, ox + 2, oy + 9, 1, 1, '#fef08a', s);
        px(ctx, ox + 13, oy + 10, 1, 1, '#38bdf8', s);
        px(ctx, ox + 3, oy + 12, 1, 1, '#f472b6', s);
      }
      if (equipped.includes('costume_dragon')) {
        ctx.fillStyle = 'rgba(250, 204, 21, 0.26)';
        ctx.beginPath(); ctx.arc(0, 0, 9.6 * s, 0, Math.PI * 2); ctx.fill();
        px(ctx, ox - 2, oy + 3, 5, 2, '#eab308', s);
        px(ctx, ox - 1, oy + 5, 4, 4, '#ca8a04', s);
        px(ctx, ox + 0, oy + 7, 3, 3, '#fde047', s);
        px(ctx, ox + 13, oy + 3, 5, 2, '#eab308', s);
        px(ctx, ox + 13, oy + 5, 4, 4, '#ca8a04', s);
        px(ctx, ox + 13, oy + 7, 3, 3, '#fde047', s);
      }
    }
  }

  if (isMon74) {
    const mon = MON74_ATLAS && MON74_ATLAS[stage];
    if (MON74_READY && mon && mon.frames) {
      const mode = (opts && opts.mode) || 'idle';
      let fKey = dir === 'back_right' ? 'up' : (['down', 'left', 'right', 'up'].includes(dir) ? dir : 'down');
      if (mode === 'sit' || mode === 'sleep') fKey = 'sit';
      else if (mode === 'happy' && mon.hasRealHappy && fKey === 'down') fKey = 'happy';
      const fr = mon.frames[fKey] || mon.frames.down;
      const drawH = size * 1.08;
      const drawW = drawH * (fr.w / Math.max(1, fr.h));
      ctx.save();
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(MON74_IMG, fr.x, fr.y, fr.w, fr.h, Math.round(-drawW / 2), Math.round(-drawH * 0.56), Math.round(drawW), Math.round(drawH));
      ctx.restore();
      if (mode === 'happy') {
        const hx = Math.round(4.5 * s), hy = Math.round(-9 * s + Math.sin(Date.now() / 160) * 3);
        ctx.fillStyle = '#f43f5e';
        ctx.fillRect(hx - 5, hy - 3, 4, 4); ctx.fillRect(hx + 1, hy - 3, 4, 4);
        ctx.fillRect(hx - 4, hy, 8, 4); ctx.fillRect(hx - 2, hy + 4, 4, 2);
      } else if (mode === 'sleep') {
        ctx.font = `bold ${Math.max(10, Math.round(size * 0.22))}px sans-serif`;
        ctx.fillStyle = '#38bdf8';
        ctx.fillText('Zzz', Math.round(3.5 * s), Math.round(-7 * s + Math.sin(Date.now() / 350) * 2));
      }
    }
  } else if (family === 'flame') {
    // Ears
    px(ctx, ox + 3, oy + 2 - (stage - 1), 2, 3 + (stage - 1), pal.dark, s);
    px(ctx, ox + 11, oy + 2 - (stage - 1), 2, 3 + (stage - 1), pal.dark, s);
    px(ctx, ox + 4, oy + 3, 1, 2, pal.accent, s);
    px(ctx, ox + 11, oy + 3, 1, 2, pal.accent, s);
    // Tail(s)
    px(ctx, ox + 1, oy + 8, 3, 4, pal.accent, s);
    if (stage >= 2) {
      px(ctx, ox + 0, oy + 6, 3, 3, pal.main, s);
      px(ctx, ox + 12, oy + 7, 3, 3, pal.accent, s);
    }
    if (stage === 3) {
      // Golden flame crown & wings
      px(ctx, ox + 5, oy + 0, 6, 2, pal.accent, s);
      px(ctx, ox + 6, oy - 1, 4, 1, pal.light, s);
    }
    // Head & body with crisp 16-bit outline
    pxBox(ctx, ox + 4, oy + 4, 8, 6, pal.main, '#0f172a', s);
    pxBox(ctx, ox + 5, oy + 10, 6, 4, pal.main, '#0f172a', s);
    px(ctx, ox + 6, oy + 10, 4, 3, pal.light, s);
    px(ctx, ox + 5, oy + 5, 2, 1, pal.light, s);
    // Legs
    px(ctx, ox + 5, oy + 14, 2, 2, pal.dark, s);
    px(ctx, ox + 9, oy + 14, 2, 2, pal.dark, s);
    if (!isBack) {
      // Eyes
      px(ctx, ox + 5, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 5, oy + 6, 1, 1, '#fff', s);
      px(ctx, ox + 9, oy + 6, 1, 1, '#fff', s);
    } else {
      px(ctx, ox + 6, oy + 5, 4, 3, pal.dark, s);
      px(ctx, ox + 6, oy + 10, 4, 3, pal.dark, s);
    }
  } else if (family === 'aqua') {
    // Shell with multi-tone ribs & outline
    pxBox(ctx, ox + 3, oy + 7, 10, 6, pal.dark, '#0f172a', s);
    px(ctx, ox + 4, oy + 8, 8, 4, pal.accent, s);
    px(ctx, ox + 5, oy + 8, 6, 1.5, '#fef9c3', s); // shell highlight
    px(ctx, ox + 7.5, oy + 8, 1, 4, pal.dark, s); // shell ridge
    if (stage >= 2) {
      pxBox(ctx, ox + 2, oy + 6, 3, 2, pal.light, '#0f172a', s);
      pxBox(ctx, ox + 11, oy + 6, 3, 2, pal.light, '#0f172a', s);
    }
    if (stage === 3) {
      px(ctx, ox + 6, oy + 2, 4, 2, pal.accent, s);
    }
    // Head with cheek & brow highlights
    pxBox(ctx, ox + 5, oy + 3, 6, 5, pal.main, '#0f172a', s);
    px(ctx, ox + 6, oy + 3.5, 4, 1.5, pal.light, s);
    if (!isBack) {
      px(ctx, ox + 6, oy + 6.5, 4, 1, pal.dark, s);
      // Eyes with white glint
      px(ctx, ox + 6, oy + 5, 1.5, 2, pal.eye, s);
      px(ctx, ox + 8.5, oy + 5, 1.5, 2, pal.eye, s);
      px(ctx, ox + 6, oy + 5, 0.8, 0.8, '#fff', s);
      px(ctx, ox + 8.5, oy + 5, 0.8, 0.8, '#fff', s);
    } else {
      // Back turtle shell dominates the back view
      pxBox(ctx, ox + 3, oy + 7, 10, 6, '#92400e', '#0f172a', s);
      px(ctx, ox + 4, oy + 8, 8, 4, '#b45309', s);
      px(ctx, ox + 7.5, oy + 8, 1, 4, '#fef3c7', s);
    }
    // Feet
    pxBox(ctx, ox + 4, oy + 13, 3, 2, pal.main, '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, pal.main, '#0f172a', s);
  } else if (family === 'leaf') {
    // Leaf / wings with vein highlights
    pxBox(ctx, ox + 6, oy + 1, 4, 3, pal.accent, '#0f172a', s);
    px(ctx, ox + 7, oy + 1.5, 2, 2, '#fef9c3', s);
    if (stage >= 2) {
      pxBox(ctx, ox + 1, oy + 6, 3, 5, pal.light, '#0f172a', s);
      pxBox(ctx, ox + 12, oy + 6, 3, 5, pal.light, '#0f172a', s);
    }
    if (stage === 3) {
      px(ctx, ox + 5, oy + 0, 6, 2, pal.accent, s);
      pxBox(ctx, ox + 0, oy + 4, 3, 6, pal.main, '#0f172a', s);
      pxBox(ctx, ox + 13, oy + 4, 3, 6, pal.main, '#0f172a', s);
    }
    // Body with multi-tone shading
    pxBox(ctx, ox + 4, oy + 4, 8, 6, pal.main, '#0f172a', s);
    px(ctx, ox + 5, oy + 4.5, 4, 1.5, pal.light, s);
    pxBox(ctx, ox + 5, oy + 10, 6, 4, pal.dark, '#0f172a', s);
    if (!isBack) {
      px(ctx, ox + 6, oy + 10, 4, 3, pal.light, s);
      px(ctx, ox + 7, oy + 11, 2, 1, '#fff', s);
      // Eyes
      px(ctx, ox + 5, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 5, oy + 6, 1, 1, '#fff', s);
      px(ctx, ox + 9, oy + 6, 1, 1, '#fff', s);
    } else {
      px(ctx, ox + 6, oy + 6, 4, 4, pal.dark, s);
      px(ctx, ox + 7, oy + 10, 2, 3, pal.main, s);
    }
    // Legs
    pxBox(ctx, ox + 5, oy + 14, 2, 2, pal.dark, '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 14, 2, 2, pal.dark, '#0f172a', s);
  } else if (family === 'spark') {
    // Long Pikachu-like ears
    pxBox(ctx, ox + 3, oy + 1, 2, 4, pal.main, '#0f172a', s);
    px(ctx, ox + 3, oy + 1, 2, 1.2, pal.eye, s);
    pxBox(ctx, ox + 11, oy + 1, 2, 4, pal.main, '#0f172a', s);
    px(ctx, ox + 11, oy + 1, 2, 1.2, pal.eye, s);
    // Lightning tail
    pxBox(ctx, ox + 12, oy + 9, 2, 3, pal.dark, '#0f172a', s);
    pxBox(ctx, ox + 13, oy + 7, 2, 3, pal.main, '#0f172a', s);
    if (stage >= 2) {
      px(ctx, ox + 1, oy + 7, 2, 4, pal.accent, s);
    }
    if (stage === 3) {
      px(ctx, ox + 5, oy + 0, 6, 2, pal.accent, s);
    }
    // Head & body with highlight + belly patch
    pxBox(ctx, ox + 4, oy + 4, 8, 6, pal.main, '#0f172a', s);
    pxBox(ctx, ox + 5, oy + 10, 6, 4, pal.main, '#0f172a', s);
    px(ctx, ox + 5, oy + 4.5, 4, 1.5, pal.light, s);
    if (!isBack) {
      px(ctx, ox + 6, oy + 10.5, 4, 3, pal.light, s);
      // Red cheeks
      px(ctx, ox + 4, oy + 8, 2, 1.2, pal.accent, s);
      px(ctx, ox + 10, oy + 8, 2, 1.2, pal.accent, s);
      // Eyes
      px(ctx, ox + 5, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 5, oy + 6, 1, 1, '#fff', s);
      px(ctx, ox + 9, oy + 6, 1, 1, '#fff', s);
    } else {
      // Back brown stripes like Pikachu
      px(ctx, ox + 5.5, oy + 10.5, 5, 1, '#78350f', s);
      px(ctx, ox + 5.5, oy + 12.5, 5, 1, '#78350f', s);
    }
    // Feet
    pxBox(ctx, ox + 5, oy + 14, 2, 2, pal.dark, '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 14, 2, 2, pal.dark, '#0f172a', s);
  } else if (family === 'ice') {
    // Ice crest & majestic wings
    px(ctx, ox + 6, oy + 1 - (stage - 1), 4, 2 + (stage - 1), pal.light, s);
    px(ctx, ox + 1, oy + 6, 3, 5 + stage, pal.dark, s);
    px(ctx, ox + 12, oy + 6, 3, 5 + stage, pal.dark, s);
    px(ctx, ox + 2, oy + 7, 2, 4, pal.light, s);
    px(ctx, ox + 12, oy + 7, 2, 4, pal.light, s);
    if (stage === 3) {
      px(ctx, ox + 5, oy + 13, 6, 3, pal.accent, s); // icy tail
    }
    // Body & head
    px(ctx, ox + 5, oy + 4, 6, 5, pal.main, s);
    px(ctx, ox + 4, oy + 8, 8, 5, pal.main, s);
    px(ctx, ox + 6, oy + 9, 4, 4, pal.light, s);
    if (!isBack) {
      // Beak & eyes
      px(ctx, ox + 7, oy + 7, 2, 2, pal.accent, s);
      px(ctx, ox + 5, oy + 5, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 5, 2, 2, pal.eye, s);
      px(ctx, ox + 5, oy + 5, 1, 1, '#fff', s);
      px(ctx, ox + 9, oy + 5, 1, 1, '#fff', s);
    } else {
      px(ctx, ox + 6, oy + 5, 4, 3, pal.dark, s);
    }
    // Talons
    px(ctx, ox + 5, oy + 13, 2, 2, pal.accent, s);
    px(ctx, ox + 9, oy + 13, 2, 2, pal.accent, s);
  } else if (family === 'ocean') {
    // Water spout
    px(ctx, ox + 7, oy + 1, 2, 3, pal.accent, s);
    if (stage >= 2) {
      px(ctx, ox + 5, oy + 0, 2, 2, pal.light, s);
      px(ctx, ox + 9, oy + 0, 2, 2, pal.light, s);
    }
    // Fins & tail
    px(ctx, ox + 1, oy + 8, 3, 4, pal.dark, s);
    px(ctx, ox + 12, oy + 8, 3, 4, pal.dark, s);
    px(ctx, ox + 5, oy + 13, 6, 2, pal.dark, s);
    // Whale body
    px(ctx, ox + 3, oy + 5, 10, 7, pal.main, s);
    px(ctx, ox + 4, oy + 9, 8, 4, pal.light, s);
    if (!isBack) {
      // Eyes
      px(ctx, ox + 5, oy + 7, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 7, 2, 2, pal.eye, s);
      px(ctx, ox + 5, oy + 7, 1, 1, '#fff', s);
      px(ctx, ox + 9, oy + 7, 1, 1, '#fff', s);
    }
  } else if (family === 'bug') {
    // Beetle Horn(s)
    px(ctx, ox + 7, oy + 0, 2, 4, pal.accent, s);
    if (stage >= 2) {
      px(ctx, ox + 5, oy + 1, 2, 3, pal.dark, s);
      px(ctx, ox + 9, oy + 1, 2, 3, pal.dark, s);
    }
    if (stage === 3) {
      px(ctx, ox + 1, oy + 5, 3, 6, pal.light, s); // golden wings
      px(ctx, ox + 12, oy + 5, 3, 6, pal.light, s);
    }
    // Armored shell
    px(ctx, ox + 4, oy + 4, 8, 5, pal.dark, s);
    px(ctx, ox + 4, oy + 8, 8, 6, pal.main, s);
    px(ctx, ox + 7, oy + 8, 2, 6, pal.dark, s);
    // 6 legs
    px(ctx, ox + 2, oy + 9, 2, 2, pal.dark, s);
    px(ctx, ox + 12, oy + 9, 2, 2, pal.dark, s);
    px(ctx, ox + 2, oy + 12, 2, 2, pal.dark, s);
    px(ctx, ox + 12, oy + 12, 2, 2, pal.dark, s);
    if (!isBack) {
      // Eyes
      px(ctx, ox + 5, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 6, 2, 2, pal.eye, s);
      px(ctx, ox + 5, oy + 6, 1, 1, '#fff', s);
      px(ctx, ox + 9, oy + 6, 1, 1, '#fff', s);
    }
  } else if (family === 'rock') {
    // Crystal spikes
    px(ctx, ox + 4, oy + 1, 2, 3, pal.accent, s);
    px(ctx, ox + 10, oy + 1, 2, 3, pal.accent, s);
    if (stage >= 2) {
      px(ctx, ox + 1, oy + 6, 3, 6, pal.dark, s);
      px(ctx, ox + 12, oy + 6, 3, 6, pal.dark, s);
    }
    if (stage === 3) {
      px(ctx, ox + 7, oy + 0, 2, 4, pal.accent, s);
    }
    // Boulder body
    px(ctx, ox + 3, oy + 4, 10, 9, pal.main, s);
    px(ctx, ox + 5, oy + 5, 6, 4, pal.light, s);
    if (!isBack) {
      // Eyes
      px(ctx, ox + 5, oy + 7, 2, 2, pal.eye, s);
      px(ctx, ox + 9, oy + 7, 2, 2, pal.eye, s);
    } else {
      px(ctx, ox + 6, oy + 8, 4, 3, pal.dark, s);
    }
    // Feet
    px(ctx, ox + 4, oy + 13, 3, 2, pal.dark, s);
    px(ctx, ox + 9, oy + 13, 3, 2, pal.dark, s);
  } else if (spriteId === 'wind_spirit') {
    // Floating cloud & wind swirl spirit
    px(ctx, ox + 5, oy + 2, 6, 3, '#e0f2fe', s);
    px(ctx, ox + 3, oy + 4, 10, 6, '#7dd3fc', s);
    px(ctx, ox + 2, oy + 6, 12, 3, '#bae6fd', s);
    px(ctx, ox + 6, oy + 10, 4, 2, '#38bdf8', s);
    px(ctx, ox + 7, oy + 12, 2, 2, '#0284c7', s); // swirl tail
    px(ctx, ox + 5, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 6, 1, 1, '#fff', s);
    px(ctx, ox + 9, oy + 6, 1, 1, '#fff', s);
  } else if (spriteId === 'crab_mon') {
    // Hermit Crab with shell & big claws
    px(ctx, ox + 4, oy + 2, 8, 6, '#f59e0b', s); // spiral shell
    px(ctx, ox + 6, oy + 1, 4, 2, '#d97706', s);
    px(ctx, ox + 5, oy + 4, 6, 2, '#fef08a', s);
    px(ctx, ox + 3, oy + 8, 10, 5, '#fb7185', s); // crab body
    // Big claws
    px(ctx, ox + 0, oy + 6, 3, 4, '#e11d48', s);
    px(ctx, ox + 13, oy + 6, 3, 4, '#e11d48', s);
    // Legs
    px(ctx, ox + 2, oy + 13, 2, 2, '#be123c', s);
    px(ctx, ox + 5, oy + 13, 2, 2, '#be123c', s);
    px(ctx, ox + 9, oy + 13, 2, 2, '#be123c', s);
    px(ctx, ox + 12, oy + 13, 2, 2, '#be123c', s);
    px(ctx, ox + 5, oy + 9, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 9, 2, 2, '#0f172a', s);
  } else if (spriteId === 'stone_golem') {
    // Wide rocky golem with heavy arms
    px(ctx, ox + 4, oy + 2, 8, 4, '#94a3b8', s);
    px(ctx, ox + 3, oy + 5, 10, 7, '#64748b', s);
    px(ctx, ox + 0, oy + 5, 3, 7, '#475569', s); // left arm
    px(ctx, ox + 13, oy + 5, 3, 7, '#475569', s); // right arm
    px(ctx, ox + 5, oy + 7, 6, 3, '#cbd5e1', s);
    px(ctx, ox + 5, oy + 4, 2, 2, '#ef4444', s); // glowing red eyes
    px(ctx, ox + 9, oy + 4, 2, 2, '#ef4444', s);
    px(ctx, ox + 4, oy + 12, 3, 3, '#334155', s);
    px(ctx, ox + 9, oy + 12, 3, 3, '#334155', s);
  } else if (spriteId === 'flower_bird') {
    // Pink bird with flower crown & wide wings
    px(ctx, ox + 6, oy + 1, 4, 2, '#facc15', s); // flower
    px(ctx, ox + 5, oy + 2, 2, 2, '#f43f5e', s);
    px(ctx, ox + 9, oy + 2, 2, 2, '#f43f5e', s);
    px(ctx, ox + 1, oy + 6, 4, 5, '#ec4899', s); // wings
    px(ctx, ox + 11, oy + 6, 4, 5, '#ec4899', s);
    px(ctx, ox + 5, oy + 4, 6, 8, '#f472b6', s);
    px(ctx, ox + 6, oy + 8, 4, 4, '#fbcfe8', s);
    px(ctx, ox + 7, oy + 6, 2, 2, '#f59e0b', s); // beak
    px(ctx, ox + 5, oy + 5, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 5, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 12, 2, 3, '#d97706', s);
    px(ctx, ox + 9, oy + 12, 2, 3, '#d97706', s);
  } else if (spriteId === 'mecha_dog') {
    // Golden robot dog with antenna & visor
    px(ctx, ox + 7, oy + 0, 2, 3, '#ef4444', s); // antenna
    px(ctx, ox + 3, oy + 3, 2, 3, '#d97706', s); // ears
    px(ctx, ox + 11, oy + 3, 2, 3, '#d97706', s);
    px(ctx, ox + 4, oy + 4, 8, 6, '#fbbf24', s);
    px(ctx, ox + 5, oy + 6, 6, 2, '#38bdf8', s); // cyber visor
    px(ctx, ox + 3, oy + 10, 10, 4, '#f59e0b', s);
    px(ctx, ox + 13, oy + 8, 2, 3, '#64748b', s); // metal tail
    px(ctx, ox + 4, oy + 14, 2, 2, '#475569', s);
    px(ctx, ox + 10, oy + 14, 2, 2, '#475569', s);
  } else if (spriteId === 'star_cat') {
    // Purple moon/star cat with pointy ears & curved tail
    px(ctx, ox + 3, oy + 1, 3, 3, '#7c3aed', s);
    px(ctx, ox + 10, oy + 1, 3, 3, '#7c3aed', s);
    px(ctx, ox + 4, oy + 4, 8, 6, '#a78bfa', s);
    px(ctx, ox + 7, oy + 4, 2, 2, '#fde047', s); // forehead star
    px(ctx, ox + 5, oy + 10, 6, 4, '#8b5cf6', s);
    px(ctx, ox + 11, oy + 9, 3, 2, '#a78bfa', s); // tail
    px(ctx, ox + 13, oy + 7, 2, 3, '#fde047', s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#fef08a', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#fef08a', s);
    px(ctx, ox + 5, oy + 14, 2, 2, '#5b21b6', s);
    px(ctx, ox + 9, oy + 14, 2, 2, '#5b21b6', s);
  } else if (spriteId === 'geo_beetle') {
    // Geometric triangle/square armored monster
    px(ctx, ox + 7, oy + 0, 2, 3, '#fde047', s);
    px(ctx, ox + 5, oy + 3, 6, 3, '#3b82f6', s);
    px(ctx, ox + 3, oy + 6, 10, 4, '#2563eb', s);
    px(ctx, ox + 1, oy + 10, 14, 3, '#1d4ed8', s); // pyramid shape
    px(ctx, ox + 5, oy + 7, 2, 2, '#fef08a', s);
    px(ctx, ox + 9, oy + 7, 2, 2, '#fef08a', s);
    px(ctx, ox + 4, oy + 13, 2, 2, '#1e3a8a', s);
    px(ctx, ox + 10, oy + 13, 2, 2, '#1e3a8a', s);
  } else if (spriteId === 'div_wizard') {
    // Wizard with tall pointed hat & magic wand
    px(ctx, ox + 7, oy + 0, 2, 2, '#fde047', s); // hat tip
    px(ctx, ox + 5, oy + 2, 6, 3, '#7e22ce', s);
    px(ctx, ox + 2, oy + 5, 12, 2, '#6b21a8', s); // hat brim
    px(ctx, ox + 4, oy + 7, 8, 6, '#c084fc', s);
    px(ctx, ox + 13, oy + 5, 2, 9, '#92400e', s); // staff
    px(ctx, ox + 12, oy + 3, 4, 3, '#38bdf8', s); // orb
    px(ctx, ox + 5, oy + 8, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 8, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 13, 2, 2, '#581c87', s);
    px(ctx, ox + 9, oy + 13, 2, 2, '#581c87', s);
  } else if (spriteId === 'water_slime') {
    // Teardrop water slime with glossy shine
    px(ctx, ox + 7, oy + 1, 2, 3, '#22d3ee', s);
    px(ctx, ox + 5, oy + 4, 6, 3, '#06b6d4', s);
    px(ctx, ox + 3, oy + 7, 10, 6, '#0891b2', s);
    px(ctx, ox + 2, oy + 10, 12, 4, '#0e7490', s);
    px(ctx, ox + 4, oy + 6, 2, 3, '#cffafe', s); // shine
    px(ctx, ox + 5, oy + 9, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 9, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 9, 1, 1, '#fff', s);
    px(ctx, ox + 9, oy + 9, 1, 1, '#fff', s);
  } else if (spriteId === 'pizza_mon') {
    // Round pizza monster with crust & pepperoni!
    px(ctx, ox + 3, oy + 2, 10, 10, '#d97706', s); // crust
    px(ctx, ox + 4, oy + 3, 8, 8, '#facc15', s); // cheese
    px(ctx, ox + 5, oy + 4, 2, 2, '#ef4444', s); // pepperoni
    px(ctx, ox + 9, oy + 8, 2, 2, '#ef4444', s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 4, oy + 12, 3, 3, '#b45309', s);
    px(ctx, ox + 9, oy + 12, 3, 3, '#b45309', s);
  } else if (spriteId === 'wheel_mech') {
    // Ferris wheel mecha ring!
    px(ctx, ox + 4, oy + 1, 8, 2, '#10b981', s);
    px(ctx, ox + 2, oy + 3, 12, 10, '#059669', s);
    px(ctx, ox + 4, oy + 5, 8, 6, '#d1fae5', s);
    px(ctx, ox + 7, oy + 2, 2, 12, '#047857', s); // spokes
    px(ctx, ox + 2, oy + 7, 12, 2, '#047857', s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#ef4444', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#ef4444', s);
    px(ctx, ox + 4, oy + 13, 8, 2, '#334155', s); // base
  } else if (family === 'kyogre') {
    // 深海滄鯨王 (multi-tone blue shading, white belly, glowing red markings & fin stripes)
    pxBox(ctx, ox + 0, oy + 5, 4, 4, '#1e40af', '#0f172a', s);
    pxBox(ctx, ox + 12, oy + 5, 4, 4, '#1e40af', '#0f172a', s);
    px(ctx, ox + 0.5, oy + 5.5, 3, 1, '#3b82f6', s);
    px(ctx, ox + 12.5, oy + 5.5, 3, 1, '#3b82f6', s);
    pxBox(ctx, ox + 3, oy + 3, 10, 8, '#1d4ed8', '#0f172a', s);
    px(ctx, ox + 5, oy + 2, 6, 2.5, '#60a5fa', s); // top highlight
    px(ctx, ox + 4, oy + 5, 8, 2, '#2563eb', s);
    if (!isBack) {
      px(ctx, ox + 4, oy + 8, 8, 3, '#f8fafc', s); // white belly
      px(ctx, ox + 5, oy + 10, 6, 1, '#cbd5e1', s); // belly shadow
      px(ctx, ox + 5, oy + 6, 2, 1.2, '#fde047', s);
      px(ctx, ox + 9, oy + 6, 2, 1.2, '#fde047', s);
    } else {
      px(ctx, ox + 4, oy + 7, 8, 3, '#1e40af', s);
    }
    px(ctx, ox + 0, oy + 6.5, 3, 1, '#ef4444', s);
    px(ctx, ox + 13, oy + 6.5, 3, 1, '#ef4444', s);
    px(ctx, ox + 4, oy + 4, 2, 2, '#ef4444', s);
    px(ctx, ox + 10, oy + 4, 2, 2, '#ef4444', s);
    pxBox(ctx, ox + 5, oy + 12, 2, 2, '#1e40af', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 12, 2, 2, '#1e40af', '#0f172a', s);
  } else if (family === 'groudon') {
    // 赤焰地神龍 (multi-tone crimson armor, dark joints, glowing gold lines, white claws)
    pxBox(ctx, ox + 5, oy + 1, 2, 2, '#f8fafc', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 1, 2, 2, '#f8fafc', '#0f172a', s);
    pxBox(ctx, ox + 1, oy + 6, 3, 4, '#dc2626', '#0f172a', s);
    pxBox(ctx, ox + 12, oy + 6, 3, 4, '#dc2626', '#0f172a', s);
    px(ctx, ox + 1.5, oy + 6.5, 2, 1.5, '#f87171', s);
    px(ctx, ox + 12.5, oy + 6.5, 2, 1.5, '#f87171', s);
    pxBox(ctx, ox + 3, oy + 6, 10, 6, '#b91c1c', '#0f172a', s);
    pxBox(ctx, ox + 4, oy + 3, 8, 4, '#dc2626', '#0f172a', s);
    px(ctx, ox + 5, oy + 3.5, 6, 1.2, '#f87171', s); // crest highlight
    px(ctx, ox + 5, oy + 7, 6, 2.2, '#1e293b', s);
    px(ctx, ox + 6, oy + 7.5, 4, 1, '#fde047', s);
    px(ctx, ox + 1, oy + 10, 2, 1, '#f8fafc', s);
    px(ctx, ox + 13, oy + 10, 2, 1, '#f8fafc', s);
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#991b1b', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#991b1b', '#0f172a', s);
    if (!isBack) {
      px(ctx, ox + 5, oy + 11, 6, 2, '#fef3c7', s);
      px(ctx, ox + 5, oy + 4, 2, 2, '#fde047', s);
      px(ctx, ox + 9, oy + 4, 2, 2, '#fde047', s);
    } else {
      // Back dorsal spikes
      px(ctx, ox + 7, oy + 5, 2, 6, '#7f1d1d', s);
      px(ctx, ox + 7, oy + 6, 2, 1, '#f8fafc', s);
      px(ctx, ox + 7, oy + 9, 2, 1, '#f8fafc', s);
    }
  } else if (family === 'lugia') {
    // 銀翼海神鳥 (silver-white body, grey wing shading, navy eye masks, blue belly)
    pxBox(ctx, ox + 0, oy + 4, 5, 4, '#f8fafc', '#0f172a', s);
    pxBox(ctx, ox + 11, oy + 4, 5, 4, '#f8fafc', '#0f172a', s);
    px(ctx, ox + 0.5, oy + 6.5, 4, 1.5, '#cbd5e1', s);
    px(ctx, ox + 11.5, oy + 6.5, 4, 1.5, '#cbd5e1', s);
    pxBox(ctx, ox + 5, oy + 7, 6, 6, '#f8fafc', '#0f172a', s);
    pxBox(ctx, ox + 6, oy + 1, 4, 5, '#f8fafc', '#0f172a', s);
    if (!isBack) {
      px(ctx, ox + 5, oy + 2, 2, 2, '#1e40af', s);
      px(ctx, ox + 9, oy + 2, 2, 2, '#1e40af', s);
      px(ctx, ox + 6, oy + 3, 1, 1, '#0f172a', s);
      px(ctx, ox + 9, oy + 3, 1, 1, '#0f172a', s);
      px(ctx, ox + 6, oy + 8, 4, 4, '#3b82f6', s);
      px(ctx, ox + 7, oy + 8.5, 2, 2, '#60a5fa', s);
    } else {
      // Back dorsal fins
      px(ctx, ox + 7, oy + 6, 2, 5, '#1e40af', s);
    }
    px(ctx, ox + 7, oy + 0, 2, 2, '#1e40af', s);
    pxBox(ctx, ox + 4, oy + 13, 3, 2, '#cbd5e1', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, '#cbd5e1', '#0f172a', s);
  } else if (family === 'rayquaza') {
    // 翡翠烈空龍 (centered head/chest for costume alignment + long sweeping serpentine coil & tail)
    // Back/outer sweeping serpentine tail rising on the right
    pxBox(ctx, ox + 12.5, oy + 7, 2.5, 5, '#047857', '#0f172a', s);
    px(ctx, ox + 14.2, oy + 6.5, 1.8, 2.5, '#ef4444', s); // crimson tail fin
    px(ctx, ox + 12.8, oy + 9.5, 2, 1.2, '#facc15', s); // golden tail ring
    // Lower sweeping S-coil across bottom
    pxBox(ctx, ox + 3, oy + 12, 11, 3, '#059669', '#0f172a', s);
    px(ctx, ox + 5, oy + 12.7, 2, 1.5, '#facc15', s);
    px(ctx, ox + 10, oy + 12.7, 2, 1.5, '#facc15', s);
    // Left lower coil bend
    pxBox(ctx, ox + 1.5, oy + 9.5, 4.5, 3.5, '#047857', '#0f172a', s);
    px(ctx, ox + 2.5, oy + 10.2, 1.5, 2, '#facc15', s);
    // Emerald wing-fins on shoulders
    pxBox(ctx, ox + 1, oy + 6, 3.5, 2.5, '#10b981', '#0f172a', s);
    pxBox(ctx, ox + 11.5, oy + 6, 3.5, 2.5, '#10b981', '#0f172a', s);
    px(ctx, ox + 1, oy + 7.8, 2.5, 0.8, '#ef4444', s);
    px(ctx, ox + 12.5, oy + 7.8, 2.5, 0.8, '#ef4444', s);
    // Centered upper torso/chest (aligns with costumes & armor)
    pxBox(ctx, ox + 4.5, oy + 6.5, 7, 5.5, '#059669', '#0f172a', s);
    px(ctx, ox + 5.5, oy + 7.5, 5, 1.3, '#facc15', s);
    // Centered dragon head + horns + golden whiskers (aligns with crowns/visors/halos)
    pxBox(ctx, ox + 5, oy + 1, 6, 5.5, '#10b981', '#0f172a', s);
    px(ctx, ox + 4, oy + 0, 2, 2, '#facc15', s);
    px(ctx, ox + 10, oy + 0, 2, 2, '#facc15', s);
    px(ctx, ox + 1.5, oy + 3, 2.5, 1, '#fde047', s);
    px(ctx, ox + 12, oy + 3, 2.5, 1, '#fde047', s);
    if (!isBack) {
      px(ctx, ox + 5.8, oy + 4.5, 1.5, 1.2, '#fde047', s);
      px(ctx, ox + 8.7, oy + 4.5, 1.5, 1.2, '#fde047', s);
      px(ctx, ox + 6.5, oy + 6, 3, 0.8, '#ef4444', s);
    } else {
      px(ctx, ox + 7, oy + 2, 2, 9, '#065f46', s);
      px(ctx, ox + 7.4, oy + 3, 1.2, 7, '#facc15', s);
    }
  } else if (family === 'dialga') {
    // 星鑽時空龍 (deep navy armored dragon, silver back crest & glowing cyan chest diamond)
    pxBox(ctx, ox + 2, oy + 3, 3, 5, '#cbd5e1', '#0f172a', s); // left silver fin
    pxBox(ctx, ox + 11, oy + 3, 3, 5, '#cbd5e1', '#0f172a', s); // right silver fin
    pxBox(ctx, ox + 3, oy + 6, 10, 6, '#1e3a8a', '#0f172a', s); // torso
    px(ctx, ox + 4, oy + 6.5, 8, 1.2, '#38bdf8', s); // cyan stripe
    pxBox(ctx, ox + 5, oy + 1, 6, 5, '#1e40af', '#0f172a', s); // head
    px(ctx, ox + 7, oy + 0, 2, 2.5, '#e2e8f0', s); // silver head crest
    if (!isBack) {
      pxBox(ctx, ox + 6.5, oy + 7.5, 3, 3, '#38bdf8', '#f8fafc', s); // chest diamond!
      px(ctx, ox + 6, oy + 3, 1.4, 1.2, '#ef4444', s);
      px(ctx, ox + 8.6, oy + 3, 1.4, 1.2, '#ef4444', s);
    } else {
      px(ctx, ox + 6.5, oy + 4, 3, 6, '#94a3b8', s);
    }
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#172554', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#172554', '#0f172a', s);
    px(ctx, ox + 4.5, oy + 14, 2, 1, '#cbd5e1', s);
    px(ctx, ox + 9.5, oy + 14, 2, 1, '#cbd5e1', s);
  } else if (family === 'arceus') {
    // 創世宇宙神 (pure white cosmic deity, golden wheel with emerald gems, tall head crest)
    // Golden cosmic wheel behind/around torso
    pxBox(ctx, ox + 1, oy + 5, 14, 6, '#eab308', '#0f172a', s);
    px(ctx, ox + 2, oy + 6, 12, 4, '#fef08a', s);
    px(ctx, ox + 1.5, oy + 5.5, 1.5, 1.5, '#10b981', s); // wheel emerald gem
    px(ctx, ox + 13, oy + 5.5, 1.5, 1.5, '#10b981', s);
    px(ctx, ox + 1.5, oy + 9, 1.5, 1.5, '#10b981', s);
    px(ctx, ox + 13, oy + 9, 1.5, 1.5, '#10b981', s);
    // White & slate body
    pxBox(ctx, ox + 4, oy + 5, 8, 7, '#f8fafc', '#0f172a', s);
    px(ctx, ox + 6, oy + 7, 4, 3, '#334155', s); // dark slate underbelly
    // Tall noble head + sweeping crest
    pxBox(ctx, ox + 5.5, oy + 0.5, 5, 5, '#f8fafc', '#0f172a', s);
    px(ctx, ox + 7, oy + 0, 4, 1.5, '#e2e8f0', s);
    if (!isBack) {
      px(ctx, ox + 6, oy + 2.2, 4, 2, '#334155', s);
      px(ctx, ox + 6.5, oy + 2.8, 1, 1, '#ef4444', s);
      px(ctx, ox + 8.5, oy + 2.8, 1, 1, '#ef4444', s);
      px(ctx, ox + 7.5, oy + 1.2, 1, 1.2, '#facc15', s); // forehead gold crest
    } else {
      px(ctx, ox + 6.5, oy + 1.5, 3, 3, '#cbd5e1', s);
    }
    // Slender white legs + golden hooves
    pxBox(ctx, ox + 4.5, oy + 12, 2.5, 3, '#f8fafc', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 12, 2.5, 3, '#f8fafc', '#0f172a', s);
    px(ctx, ox + 4.5, oy + 14, 2.5, 1, '#facc15', s);
    px(ctx, ox + 9, oy + 14, 2.5, 1, '#facc15', s);
  } else if (family === 'metagross') {
    // 星鋼巨蟹 (modeled after 傳奇寶可夢的圖鑑.jpg: steel-blue disc, silver X, 4 legs, red eyes)
    pxBox(ctx, ox + 1, oy + 7, 3, 5, '#0369a1', '#0f172a', s);
    pxBox(ctx, ox + 12, oy + 7, 3, 5, '#0369a1', '#0f172a', s);
    pxBox(ctx, ox + 3, oy + 11, 3, 3, '#0369a1', '#0f172a', s);
    pxBox(ctx, ox + 10, oy + 11, 3, 3, '#0369a1', '#0f172a', s);
    pxBox(ctx, ox + 4, oy + 4, 8, 6, '#0284c7', '#0f172a', s);
    px(ctx, ox + 5, oy + 3, 6, 8, '#38bdf8', s);
    if (!isBack) {
      px(ctx, ox + 5, oy + 4, 2, 2, '#e2e8f0', s);
      px(ctx, ox + 9, oy + 4, 2, 2, '#e2e8f0', s);
      px(ctx, ox + 7, oy + 6, 2, 2, '#e2e8f0', s);
      px(ctx, ox + 5, oy + 8, 2, 2, '#e2e8f0', s);
      px(ctx, ox + 9, oy + 8, 2, 2, '#e2e8f0', s);
      px(ctx, ox + 5, oy + 6, 2, 1, '#ef4444', s);
      px(ctx, ox + 9, oy + 6, 2, 1, '#ef4444', s);
    } else {
      px(ctx, ox + 6, oy + 5, 4, 4, '#0369a1', s);
    }
  } else if (family === 'tyranitar') {
    // 岩鎧恐龍王 (olive-green armored dino, blue chest diamond, back spikes)
    pxBox(ctx, ox + 6, oy + 1, 4, 2, '#4d7c0f', '#0f172a', s);
    pxBox(ctx, ox + 1, oy + 7, 2, 4, '#4d7c0f', '#0f172a', s);
    pxBox(ctx, ox + 13, oy + 7, 2, 4, '#4d7c0f', '#0f172a', s);
    pxBox(ctx, ox + 3, oy + 7, 10, 6, '#65a30d', '#0f172a', s);
    pxBox(ctx, ox + 4, oy + 3, 8, 4, '#65a30d', '#0f172a', s);
    if (!isBack) {
      px(ctx, ox + 6, oy + 8, 4, 4, '#38bdf8', s);
      px(ctx, ox + 5, oy + 4, 2, 2, '#0f172a', s);
      px(ctx, ox + 9, oy + 4, 2, 2, '#0f172a', s);
      px(ctx, ox + 5, oy + 4, 1, 1, '#ef4444', s);
      px(ctx, ox + 9, oy + 4, 1, 1, '#ef4444', s);
    } else {
      px(ctx, ox + 7, oy + 5, 2, 7, '#3f6212', s);
    }
    pxBox(ctx, ox + 4, oy + 13, 3, 2, '#3f6212', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, '#3f6212', '#0f172a', s);
  } else if (family === 'dragonite') {
    // 疾風胖胖龍 (orange-amber dragon, cream belly, teal wings)
    pxBox(ctx, ox + 1, oy + 5, 3, 4, '#0d9488', '#0f172a', s);
    pxBox(ctx, ox + 12, oy + 5, 3, 4, '#0d9488', '#0f172a', s);
    pxBox(ctx, ox + 4, oy + 7, 8, 6, '#f59e0b', '#0f172a', s);
    pxBox(ctx, ox + 5, oy + 3, 6, 4, '#f59e0b', '#0f172a', s);
    px(ctx, ox + 5, oy + 1, 1, 2, '#eab308', s);
    px(ctx, ox + 10, oy + 1, 1, 2, '#eab308', s);
    if (!isBack) {
      px(ctx, ox + 5, oy + 8, 6, 5, '#fef3c7', s);
      px(ctx, ox + 6, oy + 4, 1, 2, '#0f172a', s);
      px(ctx, ox + 9, oy + 4, 1, 2, '#0f172a', s);
    } else {
      px(ctx, ox + 6, oy + 8, 4, 4, '#d97706', s);
    }
    pxBox(ctx, ox + 4, oy + 13, 3, 2, '#d97706', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, '#d97706', '#0f172a', s);
  } else if (family === 'salamence') {
    // 赤翼蒼龍 (blue dragon, large crimson wings, silver belly)
    pxBox(ctx, ox + 0, oy + 2, 5, 6, '#ef4444', '#0f172a', s);
    pxBox(ctx, ox + 11, oy + 2, 5, 6, '#ef4444', '#0f172a', s);
    pxBox(ctx, ox + 4, oy + 7, 8, 6, '#0284c7', '#0f172a', s);
    pxBox(ctx, ox + 5, oy + 3, 6, 4, '#0284c7', '#0f172a', s);
    px(ctx, ox + 4, oy + 4, 2, 2, '#ef4444', s);
    px(ctx, ox + 10, oy + 4, 2, 2, '#ef4444', s);
    if (!isBack) {
      px(ctx, ox + 5, oy + 8, 6, 4, '#e2e8f0', s);
      px(ctx, ox + 6, oy + 4, 1, 2, '#fde047', s);
      px(ctx, ox + 9, oy + 4, 1, 2, '#fde047', s);
    } else {
      px(ctx, ox + 6, oy + 8, 4, 4, '#0369a1', s);
    }
    pxBox(ctx, ox + 4, oy + 13, 3, 2, '#0369a1', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, '#0369a1', '#0f172a', s);
  } else if (family === 'machamp') {
    // 四臂拳皇 (4-armed fighter, 3 gold crests, champion belt)
    pxBox(ctx, ox + 1, oy + 3, 3, 4, '#475569', '#0f172a', s);
    pxBox(ctx, ox + 12, oy + 3, 3, 4, '#475569', '#0f172a', s);
    pxBox(ctx, ox + 1, oy + 8, 3, 3, '#64748b', '#0f172a', s);
    pxBox(ctx, ox + 12, oy + 8, 3, 3, '#64748b', '#0f172a', s);
    pxBox(ctx, ox + 4, oy + 6, 8, 5, '#64748b', '#0f172a', s);
    pxBox(ctx, ox + 5, oy + 2, 6, 4, '#64748b', '#0f172a', s);
    px(ctx, ox + 6, oy + 0, 1, 2, '#eab308', s);
    px(ctx, ox + 8, oy + 0, 1, 2, '#eab308', s);
    px(ctx, ox + 10, oy + 0, 1, 2, '#eab308', s);
    px(ctx, ox + 4, oy + 10, 8, 2, '#0f172a', s);
    if (!isBack) {
      px(ctx, ox + 7, oy + 10, 2, 2, '#facc15', s);
      px(ctx, ox + 6, oy + 3, 1, 2, '#ef4444', s);
      px(ctx, ox + 9, oy + 3, 1, 2, '#ef4444', s);
    } else {
      px(ctx, ox + 6, oy + 6, 4, 3, '#475569', s);
    }
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#475569', '#0f172a', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#475569', '#0f172a', s);
  } else if (family === 'gen1') {
    const dex = stage;
    if (dex >= 1 && dex <= 3) {
      // 妙蛙草苗 -> 妙蛙花苞 -> 妙蛙花王 (unified 16-bit style)
      const main = dex === 1 ? '#4ade80' : (dex === 2 ? '#22c55e' : '#14b8a6');
      const dark = dex === 1 ? '#15803d' : '#166534';
      // Back bulb / bud / flower
      if (dex === 1) {
        pxBox(ctx, ox + 5, oy + 1, 6, 4, '#16a34a', '#0f172a', s);
        px(ctx, ox + 6, oy + 2, 2, 2, '#86efac', s);
      } else if (dex === 2) {
        pxBox(ctx, ox + 4, oy + 2, 8, 3, '#16a34a', '#0f172a', s);
        pxBox(ctx, ox + 6, oy + 0, 4, 3, '#f43f5e', '#0f172a', s);
      } else {
        pxBox(ctx, ox + 3, oy + 2, 10, 3, '#15803d', '#0f172a', s);
        pxBox(ctx, ox + 4, oy + 0, 8, 3, '#ec4899', '#0f172a', s);
        px(ctx, ox + 7, oy + 0.5, 2, 1.5, '#fde047', s);
      }
      // Body & head
      pxBox(ctx, ox + 4, oy + 5, 8, 8, main, '#0f172a', s);
      px(ctx, ox + 5, oy + 5.5, 4, 1.5, '#bbf7d0', s);
      px(ctx, ox + 10, oy + 9, 1.5, 2, dark, s);
      if (!isBack) {
        px(ctx, ox + 5, oy + 7, 2, 2, '#dc2626', s);
        px(ctx, ox + 9, oy + 7, 2, 2, '#dc2626', s);
        px(ctx, ox + 5, oy + 7, 1, 1, '#fff', s);
        px(ctx, ox + 9, oy + 7, 1, 1, '#fff', s);
      } else {
        // Prominent bulb/flower on back
        pxBox(ctx, ox + 5, oy + 5, 6, 5, dex === 1 ? '#15803d' : '#be185d', '#0f172a', s);
        px(ctx, ox + 6, oy + 6, 4, 2, dex === 1 ? '#4ade80' : '#f472b6', s);
      }
      pxBox(ctx, ox + 4, oy + 13, 3, 2, dark, '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 13, 3, 2, dark, '#0f172a', s);
    } else if (dex >= 4 && dex <= 6) {
      // 小火龍仔 -> 火恐龍 -> 噴火龍皇
      const main = dex === 5 ? '#dc2626' : '#f97316';
      const dark = dex === 5 ? '#991b1b' : '#c2410c';
      // Flame tail
      pxBox(ctx, ox + 12, oy + 9, 3, 3, '#ef4444', '#0f172a', s);
      px(ctx, ox + 12.5, oy + 8, 2, 2, '#fde047', s);
      if (dex === 6) {
        // Dragon wings & horns
        pxBox(ctx, ox + 0, oy + 3, 4, 6, '#0d9488', '#0f172a', s);
        pxBox(ctx, ox + 12, oy + 3, 4, 6, '#0d9488', '#0f172a', s);
        px(ctx, ox + 5, oy + 1, 1.5, 2, main, s);
        px(ctx, ox + 9.5, oy + 1, 1.5, 2, main, s);
      } else if (dex === 5) {
        px(ctx, ox + 7, oy + 1, 2, 2, main, s);
      }
      pxBox(ctx, ox + 4, oy + 3, 8, 6, main, '#0f172a', s);
      pxBox(ctx, ox + 5, oy + 9, 6, 5, main, '#0f172a', s);
      px(ctx, ox + 5, oy + 3.5, 4, 1.5, '#fdba74', s);
      if (!isBack) {
        px(ctx, ox + 6, oy + 9.5, 4, 4, '#fef08a', s);
        px(ctx, ox + 5, oy + 5, 2, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 5, 2, 2, '#0f172a', s);
        px(ctx, ox + 5, oy + 5, 1, 1, '#fff', s);
        px(ctx, ox + 9, oy + 5, 1, 1, '#fff', s);
      } else {
        px(ctx, ox + 6, oy + 5, 4, 4, dark, s);
      }
      pxBox(ctx, ox + 4, oy + 14, 3, 2, dark, '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 14, 3, 2, dark, '#0f172a', s);
    } else if (dex >= 7 && dex <= 9) {
      // 傑尼水龜 -> 卡咪水龜 -> 水箭重砲龜
      const main = dex === 7 ? '#38bdf8' : (dex === 8 ? '#2563eb' : '#1d4ed8');
      const dark = '#1e3a8a';
      if (dex === 9) {
        // Twin water cannons
        pxBox(ctx, ox + 2, oy + 3, 2, 4, '#94a3b8', '#0f172a', s);
        pxBox(ctx, ox + 12, oy + 3, 2, 4, '#94a3b8', '#0f172a', s);
      } else if (dex === 8) {
        pxBox(ctx, ox + 2, oy + 4, 2, 3, '#bae6fd', '#0f172a', s);
        pxBox(ctx, ox + 12, oy + 4, 2, 3, '#bae6fd', '#0f172a', s);
      }
      pxBox(ctx, ox + 3, oy + 7, 10, 6, '#92400e', '#0f172a', s);
      px(ctx, ox + 4, oy + 8, 8, 4, isBack ? '#b45309' : '#fef3c7', s);
      if (isBack) px(ctx, ox + 7.5, oy + 8, 1, 4, '#fef3c7', s);
      pxBox(ctx, ox + 5, oy + 3, 6, 5, main, '#0f172a', s);
      px(ctx, ox + 6, oy + 3.5, 4, 1.5, '#bae6fd', s);
      if (!isBack) {
        px(ctx, ox + 5.5, oy + 5, 1.5, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 5, 1.5, 2, '#0f172a', s);
        px(ctx, ox + 5.5, oy + 5, 0.8, 0.8, '#fff', s);
        px(ctx, ox + 9, oy + 5, 0.8, 0.8, '#fff', s);
      }
      pxBox(ctx, ox + 4, oy + 13, 3, 2, dark, '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 13, 3, 2, dark, '#0f172a', s);
    } else if (dex >= 16 && dex <= 18) {
      // 波波雛鳥 -> 比比鳥 -> 大比鳥王
      const main = '#b45309';
      const light = '#fef3c7';
      if (dex >= 17) {
        pxBox(ctx, ox + 6, oy + 0, 4, 3, '#ef4444', '#0f172a', s);
        if (dex === 18) px(ctx, ox + 7, oy + 0, 2, 3, '#fde047', s);
      }
      pxBox(ctx, ox + 1, oy + 6, 3, 5, main, '#0f172a', s);
      pxBox(ctx, ox + 12, oy + 6, 3, 5, main, '#0f172a', s);
      pxBox(ctx, ox + 4, oy + 4, 8, 9, main, '#0f172a', s);
      if (!isBack) {
        px(ctx, ox + 5, oy + 8, 6, 4, light, s);
        px(ctx, ox + 7, oy + 7, 2, 2, '#f59e0b', s);
        px(ctx, ox + 5, oy + 5, 2, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 5, 2, 2, '#0f172a', s);
      } else {
        px(ctx, ox + 5, oy + 5, 6, 4, '#92400e', s);
      }
      px(ctx, ox + 5, oy + 13, 2, 2, '#f59e0b', s);
      px(ctx, ox + 9, oy + 13, 2, 2, '#f59e0b', s);
    } else if (dex >= 63 && dex <= 65) {
      // 凱西念獸 -> 勇基拉 -> 胡地智者
      const main = '#facc15';
      const dark = '#92400e';
      pxBox(ctx, ox + 4, oy + 1, 2, 3, main, '#0f172a', s);
      pxBox(ctx, ox + 10, oy + 1, 2, 3, main, '#0f172a', s);
      if (dex >= 64) {
        // Silver psychic spoon(s)
        pxBox(ctx, ox + 1, oy + 6, 2, 5, '#cbd5e1', '#0f172a', s);
        if (dex === 65) pxBox(ctx, ox + 13, oy + 6, 2, 5, '#cbd5e1', '#0f172a', s);
      }
      pxBox(ctx, ox + 4, oy + 4, 8, 5, main, '#0f172a', s);
      pxBox(ctx, ox + 5, oy + 9, 6, 5, dark, '#0f172a', s);
      if (!isBack) {
        px(ctx, ox + 6, oy + 9.5, 4, 3, main, s);
        if (dex >= 64) px(ctx, ox + 7.5, oy + 4.5, 1, 1, '#ef4444', s);
        px(ctx, ox + 5, oy + 6, 2, 1.5, '#0f172a', s);
        px(ctx, ox + 9, oy + 6, 2, 1.5, '#0f172a', s);
      } else {
        px(ctx, ox + 6, oy + 5, 4, 3, '#ca8a04', s);
      }
      pxBox(ctx, ox + 5, oy + 14, 2, 2, dark, '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 14, 2, 2, dark, '#0f172a', s);
    } else if (dex >= 92 && dex <= 94) {
      // 鬼斯幽靈 -> 鬼斯通靈 -> 耿鬼冥王
      const main = dex === 92 ? '#312e81' : (dex === 93 ? '#6b21a8' : '#7e22ce');
      const aura = '#a855f7';
      px(ctx, ox + 2, oy + 3, 12, 10, 'rgba(168, 85, 247, 0.28)', s);
      if (dex >= 93) {
        pxBox(ctx, ox + 1, oy + 7, 2, 3, main, '#0f172a', s);
        pxBox(ctx, ox + 13, oy + 7, 2, 3, main, '#0f172a', s);
        pxBox(ctx, ox + 4, oy + 1, 2, 3, main, '#0f172a', s);
        pxBox(ctx, ox + 10, oy + 1, 2, 3, main, '#0f172a', s);
      }
      pxBox(ctx, ox + 4, oy + 4, 8, 8, main, '#0f172a', s);
      if (dex === 94) {
        pxBox(ctx, ox + 4, oy + 12, 3, 3, main, '#0f172a', s);
        pxBox(ctx, ox + 9, oy + 12, 3, 3, main, '#0f172a', s);
      }
      if (!isBack) {
        px(ctx, ox + 5, oy + 6, 2, 2, '#ef4444', s);
        px(ctx, ox + 9, oy + 6, 2, 2, '#ef4444', s);
        px(ctx, ox + 5.5, oy + 9, 5, 1.5, '#f8fafc', s);
      } else {
        px(ctx, ox + 7, oy + 4, 2, 6, aura, s);
      }
    } else if (dex === 123) {
      // 飛天螳螂刃 (Scyther)
      pxBox(ctx, ox + 0, oy + 5, 3, 6, '#e2e8f0', '#0f172a', s);
      pxBox(ctx, ox + 13, oy + 5, 3, 6, '#e2e8f0', '#0f172a', s);
      px(ctx, ox + 5, oy + 1, 2, 2, '#22c55e', s);
      px(ctx, ox + 9, oy + 1, 2, 2, '#22c55e', s);
      pxBox(ctx, ox + 4, oy + 3, 8, 5, '#22c55e', '#0f172a', s);
      pxBox(ctx, ox + 5, oy + 8, 6, 5, '#15803d', '#0f172a', s);
      if (!isBack) {
        px(ctx, ox + 6, oy + 8.5, 4, 3, '#fef3c7', s);
        px(ctx, ox + 5, oy + 5, 2, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 5, 2, 2, '#0f172a', s);
      } else {
        pxBox(ctx, ox + 5, oy + 7, 6, 4, '#bbf7d0', '#0f172a', s);
      }
      pxBox(ctx, ox + 4, oy + 13, 3, 2, '#15803d', '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 13, 3, 2, '#15803d', '#0f172a', s);
    } else if (dex === 127) {
      // 凱羅斯巨角 (Pinsir)
      pxBox(ctx, ox + 3, oy + 0, 2, 4, '#f8fafc', '#0f172a', s);
      pxBox(ctx, ox + 11, oy + 0, 2, 4, '#f8fafc', '#0f172a', s);
      pxBox(ctx, ox + 3, oy + 4, 10, 9, '#a16207', '#0f172a', s);
      px(ctx, ox + 5, oy + 4.5, 6, 2, '#d97706', s);
      if (!isBack) {
        px(ctx, ox + 5, oy + 6, 2, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 6, 2, 2, '#0f172a', s);
        px(ctx, ox + 6, oy + 9, 4, 3, '#f8fafc', s);
      } else {
        px(ctx, ox + 6, oy + 6, 4, 5, '#78350f', s);
      }
      pxBox(ctx, ox + 4, oy + 13, 3, 2, '#78350f', '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 13, 3, 2, '#78350f', '#0f172a', s);
    } else if (dex === 130) {
      // 蒼藍怒濤龍 (Gyarados - centered head/chest for costume alignment + long sweeping sea-serpent coil)
      // Rising sweeping tail on right with aqua tail fan
      pxBox(ctx, ox + 12.5, oy + 7, 2.5, 5, '#1d4ed8', '#0f172a', s);
      pxBox(ctx, ox + 13.5, oy + 5.5, 2.5, 2.5, '#38bdf8', '#0f172a', s);
      // Lower sweeping S-coil across bottom
      pxBox(ctx, ox + 3, oy + 12, 11, 3, '#2563eb', '#0f172a', s);
      if (!isBack) px(ctx, ox + 4.5, oy + 13.2, 8, 1.3, '#fef08a', s);
      // Left lower coil bend with white dorsal fin
      pxBox(ctx, ox + 1.5, oy + 9.5, 4.5, 3.5, '#1d4ed8', '#0f172a', s);
      px(ctx, ox + 1, oy + 8.5, 2, 1.2, '#e2e8f0', s);
      // Side pectoral fins
      pxBox(ctx, ox + 1.5, oy + 6.5, 3, 2.5, '#1d4ed8', '#0f172a', s);
      pxBox(ctx, ox + 11.5, oy + 6.5, 3, 2.5, '#1d4ed8', '#0f172a', s);
      // Centered upper torso/chest (aligns with costumes & armor)
      pxBox(ctx, ox + 4.5, oy + 6.5, 7, 5.5, '#2563eb', '#0f172a', s);
      if (!isBack) px(ctx, ox + 5.5, oy + 7.5, 5, 4, '#fef08a', s);
      // Centered dragon head + 3-pronged sky-blue crest + whiskers
      px(ctx, ox + 5, oy + 0, 1.6, 2, '#38bdf8', s);
      px(ctx, ox + 7.3, oy - 0.5, 1.4, 2.5, '#38bdf8', s);
      px(ctx, ox + 9.4, oy + 0, 1.6, 2, '#38bdf8', s);
      pxBox(ctx, ox + 4.8, oy + 1.5, 6.4, 5, '#2563eb', '#0f172a', s);
      px(ctx, ox + 1.5, oy + 4, 3, 0.9, '#bae6fd', s);
      px(ctx, ox + 11.5, oy + 4, 3, 0.9, '#bae6fd', s);
      if (!isBack) {
        px(ctx, ox + 5.6, oy + 4.5, 1.5, 1.4, '#ef4444', s);
        px(ctx, ox + 8.9, oy + 4.5, 1.5, 1.4, '#ef4444', s);
      } else {
        px(ctx, ox + 6.5, oy + 3, 3, 8, '#1e3a8a', s);
      }
    } else if (dex === 131) {
      // 拉普拉斯海龍 (Lapras)
      pxBox(ctx, ox + 3, oy + 7, 10, 6, '#94a3b8', '#0f172a', s);
      px(ctx, ox + 5, oy + 6, 2, 2, '#cbd5e1', s);
      px(ctx, ox + 9, oy + 6, 2, 2, '#cbd5e1', s);
      pxBox(ctx, ox + 5, oy + 2, 6, 6, '#38bdf8', '#0f172a', s);
      px(ctx, ox + 7, oy + 0, 2, 2, '#bae6fd', s);
      if (!isBack) {
        px(ctx, ox + 6, oy + 7, 4, 5, '#fef3c7', s);
        px(ctx, ox + 5.5, oy + 4, 1.5, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 4, 1.5, 2, '#0f172a', s);
      } else {
        px(ctx, ox + 5, oy + 8, 6, 4, '#64748b', s);
      }
      pxBox(ctx, ox + 2, oy + 12, 4, 2, '#0284c7', '#0f172a', s);
      pxBox(ctx, ox + 10, oy + 12, 4, 2, '#0284c7', '#0f172a', s);
    } else if (dex === 142) {
      // 化石翼龍王 (Aerodactyl)
      pxBox(ctx, ox + 0, oy + 3, 4, 6, '#7c3aed', '#0f172a', s);
      pxBox(ctx, ox + 12, oy + 3, 4, 6, '#7c3aed', '#0f172a', s);
      px(ctx, ox + 4, oy + 1, 2, 2, '#94a3b8', s);
      px(ctx, ox + 10, oy + 1, 2, 2, '#94a3b8', s);
      pxBox(ctx, ox + 4, oy + 3, 8, 9, '#94a3b8', '#0f172a', s);
      if (!isBack) {
        px(ctx, ox + 5, oy + 5, 2, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 5, 2, 2, '#0f172a', s);
        px(ctx, ox + 5.5, oy + 8, 5, 3, '#cbd5e1', s);
      } else {
        px(ctx, ox + 6, oy + 5, 4, 6, '#64748b', s);
      }
      pxBox(ctx, ox + 5, oy + 12, 2, 3, '#475569', '#0f172a', s);
      pxBox(ctx, ox + 9, oy + 12, 2, 3, '#475569', '#0f172a', s);
    }
  } else if (spriteId === 'wind_spirit') {
    // 微風精靈：青綠與天藍微風精靈，帶飄逸風翼與葉片
    px(ctx, ox + 1, oy + 4, 4, 3, '#a7f3d0', s);
    px(ctx, ox + 11, oy + 4, 4, 3, '#a7f3d0', s);
    px(ctx, ox + 2, oy + 7, 3, 2, '#67e8f9', s);
    px(ctx, ox + 11, oy + 7, 3, 2, '#67e8f9', s);
    pxBox(ctx, ox + 4, oy + 3, 8, 8, '#34d399', '#0f766e', s);
    px(ctx, ox + 5, oy + 4, 6, 3, '#d1fae5', s);
    px(ctx, ox + 6, oy + 1, 4, 2, '#6ee7b7', s);
    px(ctx, ox + 5.5, oy + 6, 1.5, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 6, 1.5, 2, '#0f172a', s);
    px(ctx, ox + 5.5, oy + 6, 0.7, 0.7, '#fff', s);
    px(ctx, ox + 9, oy + 6, 0.7, 0.7, '#fff', s);
    px(ctx, ox + 5, oy + 11, 6, 3, '#2dd4bf', s);
    px(ctx, ox + 6, oy + 14, 4, 1.5, '#99f6e4', s);
  } else if (spriteId === 'crab_mon') {
    // 沙灘寄居蟹：橘紅蟹螯 + 背負螺旋貝殼
    pxBox(ctx, ox + 4, oy + 1, 8, 7, '#fde68a', '#92400e', s);
    px(ctx, ox + 5, oy + 2, 6, 2, '#f59e0b', s);
    px(ctx, ox + 6, oy + 4, 4, 2, '#d97706', s);
    pxBox(ctx, ox + 3, oy + 7, 10, 6, '#fb7185', '#9f1239', s);
    pxBox(ctx, ox + 0, oy + 6, 3, 4, '#f43f5e', '#9f1239', s);
    pxBox(ctx, ox + 13, oy + 6, 3, 4, '#f43f5e', '#9f1239', s);
    px(ctx, ox + 5, oy + 9, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 9, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 9, 0.8, 0.8, '#fff', s);
    px(ctx, ox + 9, oy + 9, 0.8, 0.8, '#fff', s);
    px(ctx, ox + 3, oy + 13, 2, 2, '#e11d48', s);
    px(ctx, ox + 11, oy + 13, 2, 2, '#e11d48', s);
  } else if (spriteId === 'stone_golem') {
    // 古道石巨人：岩灰巨軀 + 青苔與金黃符文
    pxBox(ctx, ox + 3, oy + 2, 10, 10, '#78716c', '#292524', s);
    px(ctx, ox + 4, oy + 2, 4, 2, '#4d7c0f', s);
    px(ctx, ox + 9, oy + 3, 3, 1.5, '#65a30d', s);
    pxBox(ctx, ox + 0, oy + 5, 3, 6, '#57534e', '#292524', s);
    pxBox(ctx, ox + 13, oy + 5, 3, 6, '#57534e', '#292524', s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#fbbf24', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#fbbf24', s);
    px(ctx, ox + 6, oy + 9, 4, 1.5, '#f59e0b', s);
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#44403c', '#292524', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#44403c', '#292524', s);
  } else if (spriteId === 'flower_bird') {
    // 百花祈福鳥：花冠羽翼與粉金彩羽
    px(ctx, ox + 5, oy + 0, 6, 3, '#f472b6', s);
    px(ctx, ox + 7, oy + 1, 2, 2, '#fde047', s);
    pxBox(ctx, ox + 1, oy + 5, 3, 5, '#fb7185', '#9d174d', s);
    pxBox(ctx, ox + 12, oy + 5, 3, 5, '#fb7185', '#9d174d', s);
    pxBox(ctx, ox + 4, oy + 3, 8, 9, '#fef08a', '#b45309', s);
    px(ctx, ox + 5, oy + 4, 6, 3, '#fffbeb', s);
    px(ctx, ox + 5, oy + 6, 1.5, 2, '#0f172a', s);
    px(ctx, ox + 9.5, oy + 6, 1.5, 2, '#0f172a', s);
    px(ctx, ox + 7, oy + 7.5, 2, 1.5, '#f97316', s);
    px(ctx, ox + 5, oy + 12, 2, 3, '#f59e0b', s);
    px(ctx, ox + 9, oy + 12, 2, 3, '#f59e0b', s);
  } else if (spriteId === 'mecha_dog') {
    // 暖心機械犬：暖橘鋼鐵機甲犬 + 胸口愛心核心
    pxBox(ctx, ox + 2, oy + 3, 2, 5, '#ea580c', '#431407', s);
    pxBox(ctx, ox + 12, oy + 3, 2, 5, '#ea580c', '#431407', s);
    pxBox(ctx, ox + 4, oy + 2, 8, 6, '#cbd5e1', '#334155', s);
    px(ctx, ox + 5, oy + 4, 6, 2, '#38bdf8', s);
    pxBox(ctx, ox + 4, oy + 8, 8, 5, '#94a3b8', '#334155', s);
    px(ctx, ox + 6.5, oy + 9.5, 3, 2.5, '#f43f5e', s);
    pxBox(ctx, ox + 4, oy + 13, 3, 2, '#475569', '#1e293b', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, '#475569', '#1e293b', s);
  } else if (spriteId === 'star_cat') {
    // 團圓星光貓：深藍紫貓耳 + 額頭星光寶石
    px(ctx, ox + 3, oy + 1, 3, 3, '#4f46e5', s);
    px(ctx, ox + 10, oy + 1, 3, 3, '#4f46e5', s);
    px(ctx, ox + 4, oy + 2, 1.5, 1.5, '#f472b6', s);
    px(ctx, ox + 10.5, oy + 2, 1.5, 1.5, '#f472b6', s);
    pxBox(ctx, ox + 4, oy + 3, 8, 9, '#6366f1', '#1e1b4b', s);
    px(ctx, ox + 7, oy + 4, 2, 2, '#fde047', s);
    px(ctx, ox + 5, oy + 6.5, 2, 2, '#fef08a', s);
    px(ctx, ox + 9, oy + 6.5, 2, 2, '#fef08a', s);
    px(ctx, ox + 12, oy + 8, 3, 2, '#fde047', s);
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#4338ca', '#1e1b4b', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#4338ca', '#1e1b4b', s);
  } else if (spriteId === 'geo_beetle') {
    // 三角鐵甲獸：幾何三角鋼甲 + 翡翠甲殼
    px(ctx, ox + 6, oy + 0, 4, 3, '#fde047', s);
    px(ctx, ox + 7, oy + 0, 2, 2, '#f59e0b', s);
    pxBox(ctx, ox + 3, oy + 3, 10, 9, '#10b981', '#064e3b', s);
    px(ctx, ox + 5, oy + 4, 6, 3, '#a7f3d0', s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 1, oy + 7, 2, 4, '#64748b', s);
    px(ctx, ox + 13, oy + 7, 2, 4, '#64748b', s);
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#047857', '#064e3b', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#047857', '#064e3b', s);
  } else if (spriteId === 'div_wizard') {
    // 除號魔術師：魔法尖帽 + 紫袍 + 發光魔法杖
    pxBox(ctx, ox + 4, oy + 0, 8, 3, '#581c87', '#1e1b4b', s);
    px(ctx, ox + 2, oy + 3, 12, 1.5, '#facc15', s);
    pxBox(ctx, ox + 4, oy + 4, 8, 9, '#7c3aed', '#2e1065', s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#fef08a', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#fef08a', s);
    px(ctx, ox + 13, oy + 4, 1.5, 9, '#92400e', s);
    px(ctx, ox + 12.5, oy + 2, 2.5, 2.5, '#38bdf8', s);
    pxBox(ctx, ox + 4, oy + 13, 3, 2, '#4c1d95', '#1e1b4b', s);
    pxBox(ctx, ox + 9, oy + 13, 3, 2, '#4c1d95', '#1e1b4b', s);
  } else if (spriteId === 'water_slime') {
    // 水壺史萊姆：透明水壺造型藍水史萊姆 + 水位與提把
    px(ctx, ox + 5, oy + 1, 6, 2, '#94a3b8', s);
    px(ctx, ox + 12, oy + 5, 3, 5, '#64748b', s);
    px(ctx, ox + 12, oy + 6, 2, 3, '#e0f2fe', s);
    pxBox(ctx, ox + 3, oy + 3, 10, 10, '#38bdf8', '#0369a1', s);
    px(ctx, ox + 4, oy + 4, 8, 3, '#bae6fd', s);
    px(ctx, ox + 5, oy + 7, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 7, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 7, 0.8, 0.8, '#fff', s);
    px(ctx, ox + 9, oy + 7, 0.8, 0.8, '#fff', s);
    px(ctx, ox + 5, oy + 11, 6, 2, '#0284c7', s);
  } else if (spriteId === 'pizza_mon') {
    // 披薩分身獸：金黃三角披薩外皮 + 起司與臘腸片
    pxBox(ctx, ox + 3, oy + 2, 10, 2.5, '#d97706', '#78350f', s);
    pxBox(ctx, ox + 3, oy + 4, 10, 8, '#fde047', '#b45309', s);
    px(ctx, ox + 4.5, oy + 5, 2, 2, '#ef4444', s);
    px(ctx, ox + 9.5, oy + 9, 2, 2, '#ef4444', s);
    px(ctx, ox + 5, oy + 7, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 7, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 7, 0.8, 0.8, '#fff', s);
    px(ctx, ox + 9, oy + 7, 0.8, 0.8, '#fff', s);
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#b45309', '#78350f', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#b45309', '#78350f', s);
  } else if (spriteId === 'wheel_mech') {
    // 摩天輪機甲：環狀摩天輪光環 + 鋼鐵機器人核心
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = Math.max(2, s * 1.1);
    ctx.beginPath(); ctx.arc(0, -1 * s, 6.5 * s, 0, Math.PI * 2); ctx.stroke();
    px(ctx, ox + 7, oy + 0, 2, 2, '#f43f5e', s);
    px(ctx, ox + 1, oy + 6, 2, 2, '#facc15', s);
    px(ctx, ox + 13, oy + 6, 2, 2, '#4ade80', s);
    pxBox(ctx, ox + 4, oy + 4, 8, 8, '#94a3b8', '#1e293b', s);
    px(ctx, ox + 5, oy + 6, 6, 2, '#22d3ee', s);
    pxBox(ctx, ox + 4, oy + 12, 3, 3, '#475569', '#1e293b', s);
    pxBox(ctx, ox + 9, oy + 12, 3, 3, '#475569', '#1e293b', s);
  } else {
    // Gym Bosses (Dragon, Titan, Star God)
    const bossColors = {
      gym_dragon_chi: ['#10b981', '#a7f3d0', '#064e3b'],
      gym_titan_math: ['#3b82f6', '#bfdbfe', '#1e3a8a'],
      gym_boss_star: ['#f59e0b', '#fef08a', '#7c2d12'],
    };
    const [m, l, d] = bossColors[spriteId] || ['#ec4899', '#fbcfe8', '#831843'];
    px(ctx, ox + 4, oy + 0, 8, 2, '#fde047', s);
    px(ctx, ox + 0, oy + 4, 3, 7, d, s);
    px(ctx, ox + 13, oy + 4, 3, 7, d, s);
    px(ctx, ox + 3, oy + 3, 10, 9, m, s);
    px(ctx, ox + 5, oy + 5, 6, 5, l, s);
    px(ctx, ox + 4, oy + 12, 3, 3, d, s);
    px(ctx, ox + 9, oy + 12, 3, 3, d, s);
    px(ctx, ox + 5, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 9, oy + 6, 2, 2, '#0f172a', s);
    px(ctx, ox + 5, oy + 6, 1, 1, '#fff', s);
    px(ctx, ox + 9, oy + 6, 1, 1, '#fff', s);
  }

  // ====== 32x32 Fine Micro-Pixel Detail Pass (smaller, richer color blocks!) ======
  const f = (x, y, w, h, col) => mp(ctx, ox + x, oy + y, w, h, col, s);
  // Subtle universal top-left rim highlight & bottom-right pixel shadow on torso
  f(5.5, 4.5, 1.5, 0.5, 'rgba(255,255,255,0.45)');
  f(7.5, 4.5, 1.0, 0.5, 'rgba(255,255,255,0.3)');
  f(9.5, 11.5, 1.5, 0.5, 'rgba(0,0,0,0.22)');
  f(9.0, 12.0, 2.0, 0.5, 'rgba(0,0,0,0.22)');

  if (isMon74) {
    const mon = MON74_ATLAS && MON74_ATLAS[stage];
    if (MON74_READY && mon && mon.frames) {
      const mode = (opts && opts.mode) || 'idle';
      let fKey = dir === 'back_right' ? 'up' : (['down', 'left', 'right', 'up'].includes(dir) ? dir : 'down');
      if (mode === 'sit' || mode === 'sleep') fKey = 'sit';
      else if (mode === 'happy' && mon.hasRealHappy && fKey === 'down') fKey = 'happy';
      const fr = mon.frames[fKey] || mon.frames.down;
      const drawH = size * 1.08;
      const drawW = drawH * (fr.w / Math.max(1, fr.h));
      ctx.save();
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(MON74_IMG, fr.x, fr.y, fr.w, fr.h, Math.round(-drawW / 2), Math.round(-drawH * 0.56), Math.round(drawW), Math.round(drawH));
      ctx.restore();
      if (mode === 'happy') {
        const hx = Math.round(4.5 * s), hy = Math.round(-9 * s + Math.sin(Date.now() / 160) * 3);
        ctx.fillStyle = '#f43f5e';
        ctx.fillRect(hx - 5, hy - 3, 4, 4); ctx.fillRect(hx + 1, hy - 3, 4, 4);
        ctx.fillRect(hx - 4, hy, 8, 4); ctx.fillRect(hx - 2, hy + 4, 4, 2);
      } else if (mode === 'sleep') {
        ctx.font = `bold ${Math.max(10, Math.round(size * 0.22))}px sans-serif`;
        ctx.fillStyle = '#38bdf8';
        ctx.fillText('Zzz', Math.round(3.5 * s), Math.round(-7 * s + Math.sin(Date.now() / 350) * 2));
      }
    }
  } else if (family === 'flame') {
    f(4.5, 4.5, 1, 0.5, '#fef08a'); f(6, 5, 1.5, 0.5, pal.light);
    f(4.5, 7.5, 1, 0.5, '#fb7185'); f(10.5, 7.5, 1, 0.5, '#fb7185'); // blush
    f(6.5, 10.5, 1, 0.5, '#fff'); f(7, 11.5, 2, 0.5, pal.accent); // belly fur
    f(1.5, 9, 1, 1, '#fef08a'); f(1.5, 10.5, 1, 1, '#ef4444'); // flame tail sparks
  } else if (family === 'aqua') {
    f(5.5, 3.5, 2, 0.5, '#e0f2fe'); f(5.5, 7, 1, 0.5, '#fb7185'); f(9.5, 7, 1, 0.5, '#fb7185');
    f(4.5, 8.5, 2.5, 0.5, '#fef9c3'); f(8.5, 8.5, 2.5, 0.5, '#fef9c3'); // shell tiles
    f(4.5, 10.5, 2.5, 0.5, pal.dark); f(8.5, 10.5, 2.5, 0.5, pal.dark);
  } else if (family === 'leaf') {
    f(6.5, 1.5, 1, 0.5, '#fff'); f(7.5, 2, 0.5, 1.5, pal.dark); // leaf vein
    f(4.5, 5, 2, 0.5, pal.light); f(6.5, 10.5, 1, 0.5, '#fff');
    f(5, 12, 1, 0.5, pal.dark); f(9.5, 12, 1, 0.5, pal.dark);
  } else if (family === 'spark') {
    f(4.5, 4.5, 2, 0.5, '#fef9c3'); f(7, 5, 1.5, 0.5, '#fef9c3');
    f(4.5, 8, 0.8, 0.5, '#fca5a5'); f(10.5, 8, 0.8, 0.5, '#fca5a5'); // electric cheek glow
    f(6, 11, 1.5, 0.5, '#fff'); f(8.5, 11.5, 1.5, 0.5, pal.dark);
    f(13.5, 7.5, 1, 0.5, '#fef08a');
  } else if (family === 'kyogre') {
    f(5, 2.5, 2, 0.5, '#bae6fd'); f(8, 2.5, 1.5, 0.5, '#93c5fd');
    f(3.5, 4.5, 0.8, 0.5, '#fca5a5'); f(11.5, 4.5, 0.8, 0.5, '#fca5a5'); // red glow
    f(1, 6, 1.5, 0.5, '#60a5fa'); f(13.5, 6, 1.5, 0.5, '#60a5fa');
    f(5, 8.5, 2, 0.5, '#fff'); f(8.5, 8.5, 2, 0.5, '#fff');
    f(4.5, 9.5, 7, 0.5, '#e2e8f0'); f(5.5, 10.5, 5, 0.5, '#94a3b8');
  } else if (family === 'groudon') {
    f(4.5, 3.5, 2, 0.5, '#fca5a5'); f(9, 3.5, 1.5, 0.5, '#fca5a5');
    f(3.5, 6.5, 1.5, 0.5, '#ef4444'); f(11, 6.5, 1.5, 0.5, '#ef4444');
    f(6.5, 7.5, 3, 0.5, '#fef08a'); f(5.5, 9, 5, 0.5, '#7f1d1d'); // armor plates
    f(5.5, 11.5, 1.5, 0.5, '#fff'); f(8.5, 11.5, 1.5, 0.5, '#fff');
  } else if (family === 'lugia') {
    f(1, 4.5, 3, 0.5, '#fff'); f(12, 4.5, 3, 0.5, '#fff');
    f(1, 6, 3.5, 0.5, '#e2e8f0'); f(11.5, 6, 3.5, 0.5, '#e2e8f0');
    f(6.5, 8.5, 1.5, 0.5, '#93c5fd'); f(8, 10, 1.5, 0.5, '#1d4ed8');
  } else if (family === 'rayquaza') {
    f(5.5, 1.5, 3, 0.5, '#6ee7b7'); f(5, 7.2, 6, 0.5, '#fef08a');
    f(4.5, 11.4, 7, 0.5, '#fde047'); f(1.5, 4.5, 1.5, 0.5, '#34d399'); f(13, 4.5, 1.5, 0.5, '#34d399');
  } else if (family === 'dialga') {
    f(6, 1.5, 2.5, 0.5, '#93c5fd'); f(2.5, 4, 1.5, 0.5, '#fff'); f(12, 4, 1.5, 0.5, '#fff');
    f(7, 8, 2, 0.5, '#e0f2fe'); f(4.5, 6.8, 7, 0.5, '#7dd3fc');
  } else if (family === 'arceus') {
    f(6, 1, 2.5, 0.5, '#fff'); f(5, 5.5, 6, 0.5, '#fff');
    f(2, 6.2, 1.5, 0.5, '#fef9c3'); f(12.5, 6.2, 1.5, 0.5, '#fef9c3');
    f(7, 4.5, 2, 0.5, '#facc15');
  } else if (family === 'metagross') {
    f(5, 3.5, 2.5, 0.5, '#bae6fd'); f(8.5, 3.5, 2, 0.5, '#7dd3fc');
    f(5.5, 4.5, 1, 0.5, '#fff'); f(9.5, 4.5, 1, 0.5, '#fff'); // silver X glint
    f(1.5, 8, 1.5, 0.5, '#38bdf8'); f(13, 8, 1.5, 0.5, '#38bdf8'); // leg joints
  } else if (family === 'tyranitar') {
    f(4.5, 3.5, 2, 0.5, '#bef264'); f(4, 7.5, 2, 0.5, '#a3e635');
    f(6.5, 8.5, 1.5, 0.5, '#bae6fd'); f(7, 10.5, 2, 0.5, '#0284c7'); // chest gem
    f(3.5, 10, 1.5, 0.5, '#3f6212'); f(11, 10, 1.5, 0.5, '#3f6212');
  } else if (family === 'dragonite') {
    f(5.5, 3.5, 2, 0.5, '#fde68a'); f(1.5, 5.5, 1.5, 0.5, '#5eead4'); f(13, 5.5, 1.5, 0.5, '#5eead4');
    f(5.5, 9, 5, 0.5, '#fde68a'); f(5.5, 10.5, 5, 0.5, '#fde68a'); f(5.5, 12, 5, 0.5, '#f59e0b'); // belly stripes
  } else if (family === 'salamence') {
    f(0.5, 2.5, 3, 0.5, '#fca5a5'); f(12.5, 2.5, 3, 0.5, '#fca5a5'); // wing highlight
    f(0.5, 5.5, 3.5, 0.5, '#b91c1c'); f(12, 5.5, 3.5, 0.5, '#b91c1c');
    f(5.5, 8.5, 5, 0.5, '#f8fafc'); f(5.5, 10, 5, 0.5, '#cbd5e1');
  } else if (family === 'machamp') {
    f(5.5, 2.5, 2, 0.5, '#94a3b8'); f(4.5, 6.5, 2.5, 0.5, '#94a3b8'); f(9, 6.5, 2.5, 0.5, '#94a3b8'); // pecs
    f(7, 7.5, 2, 0.5, '#475569'); f(7, 10.5, 1, 0.5, '#fef08a'); // belt glint
    f(1.5, 3.5, 1.5, 0.5, '#94a3b8'); f(13, 3.5, 1.5, 0.5, '#94a3b8');
  } else if (!isMon74) {
    // Stage monsters & other pets: crisp fine highlight & shading blocks
    f(4.5, 4.5, 2, 0.5, 'rgba(255,255,255,0.55)');
    f(5.5, 8.5, 4, 0.5, 'rgba(255,255,255,0.28)');
    f(5.5, 10.5, 4, 0.5, 'rgba(0,0,0,0.22)');
  }

  // Draw equipped items directly on the pet!
  if (isSide) {
    // Side-profile shading on the rear-left side of the head so the pet faces right cleanly
    ctx.fillStyle = 'rgba(15, 23, 42, 0.22)';
    ctx.fillRect(Math.round((ox + 4) * s), Math.round((oy + 4) * s), Math.round(3.5 * s), Math.round(4.5 * s));
  }
  if (Array.isArray(equipped) && equipped.length > 0) {
    if (isMon74) {
      // Non-occluding floating crowns/halos & outer side accessories (never cover monster face/body!)
      const fl = Math.sin(Date.now() / 280) * 0.35;
      if (equipped.includes('champion_crown') || equipped.includes('costume_dragon')) {
        px(ctx, ox + 5.5, oy - 1.8 + fl, 5, 1.5, '#facc15', s);
        px(ctx, ox + 5.5, oy - 2.6 + fl, 1, 1, '#fde047', s);
        px(ctx, ox + 7.5, oy - 2.6 + fl, 1.2, 1, '#ef4444', s);
        px(ctx, ox + 9.5, oy - 2.6 + fl, 1, 1, '#fde047', s);
      }
      if (equipped.includes('costume_angel')) {
        ctx.strokeStyle = '#fde047'; ctx.lineWidth = Math.max(1.5, 0.35 * s);
        ctx.beginPath(); ctx.ellipse(0, (-8.8 + fl) * s, 3.2 * s, 0.9 * s, 0, 0, Math.PI * 2); ctx.stroke();
      }
      if (equipped.includes('costume_cosmic')) {
        px(ctx, ox + 7.2, oy - 2.6 + fl, 1.6, 1.6, '#fde047', s);
        px(ctx, ox - 2, oy + 1 - fl, 1.2, 1.2, '#38bdf8', s);
        px(ctx, ox + 16.5, oy + 3 + fl, 1.2, 1.2, '#f472b6', s);
        px(ctx, ox - 1.5, oy + 11 + fl, 1, 1, '#fef08a', s);
      }
      if (equipped.includes('costume_infernal')) {
        px(ctx, ox - 1.8, oy + 2 - fl, 1.2, 1.2, '#f97316', s);
        px(ctx, ox + 16.4, oy + 5 + fl, 1.2, 1.2, '#ef4444', s);
      }
      if (equipped.includes('costume_mecha')) {
        // Subtle floating cyber brackets on outer corners
        px(ctx, ox - 2.2, oy + 0, 1.8, 0.6, '#38bdf8', s);
        px(ctx, ox - 2.2, oy + 0, 0.6, 1.8, '#38bdf8', s);
        px(ctx, ox + 16.4, oy + 0, 1.8, 0.6, '#38bdf8', s);
        px(ctx, ox + 17.6, oy + 0, 0.6, 1.8, '#38bdf8', s);
      }
      if (equipped.includes('mythic_sword')) {
        px(ctx, ox + 14.5, oy + 3, 1, 5, '#38bdf8', s);
        px(ctx, ox + 14.5, oy + 2, 1, 1, '#e0f2fe', s);
        px(ctx, ox + 13.5, oy + 8, 3, 1, '#facc15', s);
        px(ctx, ox + 14.5, oy + 9, 1, 2, '#78350f', s);
      }
      if (equipped.includes('lucky_clover')) {
        px(ctx, ox + 14, oy + 1, 1.6, 1.6, '#22c55e', s);
        px(ctx, ox + 15, oy + 0.3, 1.6, 1.6, '#4ade80', s);
      }
      if (equipped.includes('guardian_charm')) {
        px(ctx, ox - 2, oy + 9, 2.5, 2.5, '#3b82f6', s);
        px(ctx, ox - 2, oy + 9, 2.5, 0.8, '#fde047', s);
      }
    } else {
    if (equipped.includes('wind_boots')) {
      px(ctx, ox + 4, oy + 14, 3, 2, '#0284c7', s);
      px(ctx, ox + 9, oy + 14, 3, 2, '#0284c7', s);
      px(ctx, ox + 3, oy + 14, 1, 1, '#ffffff', s);
      px(ctx, ox + 12, oy + 14, 1, 1, '#ffffff', s);
    }
    if (equipped.includes('power_band')) {
      px(ctx, ox + 4, oy + 4, 8, 1, '#ef4444', s);
      px(ctx, ox + 2, oy + 4, 2, 1, '#dc2626', s);
      px(ctx, ox + 1, oy + 5, 2, 1, '#dc2626', s);
    }
    if (equipped.includes('wise_glasses')) {
      if (!isBack) {
        px(ctx, ox + 4, oy + 6, 3, 2, '#0f172a', s);
        px(ctx, ox + 9, oy + 6, 3, 2, '#0f172a', s);
        px(ctx, ox + 7, oy + 6, 2, 1, '#38bdf8', s);
        px(ctx, ox + 5, oy + 6, 1, 1, '#bae6fd', s);
        px(ctx, ox + 10, oy + 6, 1, 1, '#bae6fd', s);
      } else {
        px(ctx, ox + 4, oy + 6, 8, 1, '#0f172a', s);
      }
    }
    if (equipped.includes('lucky_clover')) {
      px(ctx, ox + 11, oy + 2, 2, 2, '#22c55e', s);
      px(ctx, ox + 12, oy + 1, 2, 2, '#4ade80', s);
      px(ctx, ox + 12, oy + 4, 1, 1, '#15803d', s);
    }
    if (equipped.includes('guardian_charm')) {
      px(ctx, ox + 10, oy + 10, 3, 3, '#3b82f6', s);
      px(ctx, ox + 10, oy + 10, 3, 1, '#fde047', s);
      px(ctx, ox + 11, oy + 11, 1, 2, '#ffffff', s);
    }
    if (equipped.includes('literary_pen')) {
      px(ctx, ox + 12, oy + 8, 1, 4, '#1e293b', s);
      px(ctx, ox + 12, oy + 7, 1, 1, '#facc15', s);
      px(ctx, ox + 13, oy + 9, 1, 2, '#facc15', s);
    }
    if (equipped.includes('math_compass')) {
      px(ctx, ox + 2, oy + 9, 1, 3, '#facc15', s);
      px(ctx, ox + 3, oy + 10, 1, 3, '#eab308', s);
      px(ctx, ox + 2, oy + 8, 2, 1, '#94a3b8', s);
    }
    if (equipped.includes('champion_crown')) {
      px(ctx, ox + 5, oy + 0, 6, 2, '#facc15', s);
      px(ctx, ox + 5, oy - 1, 1, 1, '#fde047', s);
      px(ctx, ox + 7, oy - 1, 2, 1, '#ef4444', s);
      px(ctx, ox + 10, oy - 1, 1, 1, '#fde047', s);
    }
    if (equipped.includes('mythic_sword')) {
      // Glowing mythic blade held on the right side
      px(ctx, ox + 13, oy + 4, 1, 5, '#38bdf8', s);
      px(ctx, ox + 13, oy + 3, 1, 1, '#e0f2fe', s);
      px(ctx, ox + 12, oy + 9, 3, 1, '#facc15', s);
      px(ctx, ox + 13, oy + 10, 1, 2, '#78350f', s);
    }
    if (equipped.includes('costume_mecha')) {
      // Mecha visor/helmet, antenna, titanium shoulder pads & chest/back reactor
      px(ctx, ox + 7, oy + 0, 2, 2, '#38bdf8', s);
      if (!isBack) {
        px(ctx, ox + 4, oy + 5, 8, 2, '#0ea5e9', s);
        px(ctx, ox + 5, oy + 5, 6, 1, '#e0f2fe', s);
        px(ctx, ox + 7, oy + 10, 2, 2, '#22d3ee', s);
      } else {
        pxBox(ctx, ox + 4, oy + 4, 8, 2, '#475569', '#0f172a', s);
        pxBox(ctx, ox + 4, oy + 8, 8, 4, '#64748b', '#0f172a', s);
        px(ctx, ox + 6, oy + 9, 4, 2, '#38bdf8', s);
      }
      px(ctx, ox + 3, oy + 9, 3, 2, '#94a3b8', s);
      px(ctx, ox + 10, oy + 9, 3, 2, '#94a3b8', s);
    }
    if (equipped.includes('costume_angel')) {
      // Floating golden halo & sacred chest/back sash
      px(ctx, ox + 5, oy - 1, 6, 1, '#facc15', s);
      px(ctx, ox + 6, oy - 2, 4, 1, '#fef08a', s);
      px(ctx, ox + 5, oy + 10, 6, 2, '#f8fafc', s);
      px(ctx, ox + 7, oy + 10, 2, 2, '#facc15', s);
    }
    if (equipped.includes('costume_infernal')) {
      // Curved demon horns, spiked shoulder armor & ember core
      px(ctx, ox + 3, oy + 0, 2, 3, '#991b1b', s);
      px(ctx, ox + 2, oy - 1, 1, 2, '#ef4444', s);
      px(ctx, ox + 11, oy + 0, 2, 3, '#991b1b', s);
      px(ctx, ox + 13, oy - 1, 1, 2, '#ef4444', s);
      px(ctx, ox + 3, oy + 9, 3, 2, '#1e1b4b', s);
      px(ctx, ox + 10, oy + 9, 3, 2, '#1e1b4b', s);
      px(ctx, ox + 7, oy + 10, 2, 2, '#f97316', s);
    }
    if (equipped.includes('costume_cosmic')) {
      // Cosmic crescent star crown & galaxy chest/cape
      px(ctx, ox + 5, oy + 0, 6, 1, '#a855f7', s);
      px(ctx, ox + 7, oy - 1, 2, 2, '#fde047', s);
      if (isBack) {
        pxBox(ctx, ox + 3, oy + 8, 10, 6, '#5b21b6', '#0f172a', s);
        px(ctx, ox + 4, oy + 9, 8, 4, '#7c3aed', s);
        px(ctx, ox + 5, oy + 10, 1, 1, '#fef08a', s);
        px(ctx, ox + 10, oy + 11, 1, 1, '#38bdf8', s);
      } else {
        px(ctx, ox + 7, oy + 10, 2, 2, '#38bdf8', s);
        px(ctx, ox + 6, oy + 11, 4, 1, '#c084fc', s);
      }
    }
    if (equipped.includes('costume_dragon')) {
      // Imperial dragon-horn crown & golden scale armor
      px(ctx, ox + 4, oy + 0, 8, 2, '#facc15', s);
      px(ctx, ox + 3, oy - 1, 2, 2, '#eab308', s);
      px(ctx, ox + 11, oy - 1, 2, 2, '#eab308', s);
      px(ctx, ox + 7, oy + 0, 2, 1, '#ef4444', s);
      px(ctx, ox + 3, oy + 9, 3, 2, '#eab308', s);
      px(ctx, ox + 10, oy + 9, 3, 2, '#eab308', s);
      px(ctx, ox + 6, oy + 10, 4, 2, '#fde047', s);
      px(ctx, ox + 7, oy + 10, 2, 1, '#ef4444', s);
    }
    }
  }
  ctx.restore();
}

export function drawPixelBall(ctx, ballId, cx, cy, size = 48, angle = 0) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(angle);
  const r = size / 2;
  const topColor = ballId === 'master_ball' ? '#9333ea' : (ballId === 'great_ball' ? '#2563eb' : '#ef4444');
  const hiColor = ballId === 'master_ball' ? '#c084fc' : (ballId === 'great_ball' ? '#60a5fa' : '#f87171');

  // Outer pixel-art black outline
  ctx.fillStyle = '#0f172a';
  ctx.beginPath(); ctx.arc(0, 0, r + 3, 0, Math.PI * 2); ctx.fill();

  // Top hemisphere
  ctx.fillStyle = topColor;
  ctx.beginPath(); ctx.arc(0, 0, r, Math.PI, 0); ctx.fill();
  // Bottom white hemisphere
  ctx.fillStyle = '#f8fafc';
  ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI); ctx.fill();
  // Pixel highlight
  ctx.fillStyle = hiColor;
  ctx.fillRect(-r * 0.45, -r * 0.65, r * 0.35, r * 0.25);

  if (ballId === 'great_ball') {
    ctx.fillStyle = '#ef4444';
    ctx.fillRect(-r * 0.65, -r * 0.45, r * 0.3, r * 0.2);
    ctx.fillRect(r * 0.35, -r * 0.45, r * 0.3, r * 0.2);
  } else if (ballId === 'master_ball') {
    ctx.fillStyle = '#f472b6';
    ctx.fillRect(-r * 0.65, -r * 0.5, r * 0.3, r * 0.22);
    ctx.fillRect(r * 0.35, -r * 0.5, r * 0.3, r * 0.22);
    ctx.fillStyle = '#ffffff';
    ctx.font = `bold ${Math.round(r * 0.55)}px monospace`;
    ctx.textAlign = 'center';
    ctx.fillText('M', 0, -r * 0.32);
  }

  // Center black band & button
  ctx.fillStyle = '#0f172a';
  ctx.fillRect(-r, -r * 0.14, r * 2, r * 0.28);
  ctx.beginPath(); ctx.arc(0, 0, r * 0.32, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#ffffff';
  ctx.beginPath(); ctx.arc(0, 0, r * 0.18, 0, Math.PI * 2); ctx.fill();
  ctx.restore();
}

export function drawPlayerSprite(ctx, cx, cy, size = 36, dir = 'down', frame = 0) {
  // Use the exact Red-Cap Trainer sprite sheet from OpenmonSpriteSet2.png (char 0)
  if (npcSheet2.complete && npcSheet2.naturalWidth > 0) {
    drawNPCSprite(ctx, 2, 0, cx, cy, size * 1.15, dir, frame);
    return;
  }
  ctx.save();
  ctx.translate(cx, cy);
  const s = size / 16;
  const ox = -8;
  const oy = -8;
  const step = frame % 2;

  // Ground shadow
  ctx.fillStyle = 'rgba(0,0,0,0.32)';
  ctx.beginPath();
  ctx.ellipse(0, 7.2 * s, 5.2 * s, 2.1 * s, 0, 0, Math.PI * 2);
  ctx.fill();

  // Trainer Cap (Pokemon Red/Emerald style with white front emblem & visor)
  pxBox(ctx, ox + 3, oy + 0.5, 10, 3.5, '#ef4444', '#0f172a', s);
  px(ctx, ox + 5, oy + 1.5, 6, 1.5, '#ffffff', s); // white cap band
  if (dir !== 'up') {
    px(ctx, ox + 3, oy + 3.2, 10, 1.2, '#b91c1c', s); // cap visor
  }

  // Hair & Face
  if (dir === 'up') {
    pxBox(ctx, ox + 3.5, oy + 4, 9, 4.5, '#1e293b', '#0f172a', s);
  } else if (dir === 'left') {
    pxBox(ctx, ox + 4, oy + 4, 8, 4.5, '#fed7aa', '#0f172a', s);
    px(ctx, ox + 8, oy + 4, 4, 4, '#1e293b', s); // back hair
    px(ctx, ox + 5, oy + 5.5, 1.5, 2, '#0f172a', s); // eye
  } else if (dir === 'right') {
    pxBox(ctx, ox + 4, oy + 4, 8, 4.5, '#fed7aa', '#0f172a', s);
    px(ctx, ox + 4, oy + 4, 4, 4, '#1e293b', s); // back hair
    px(ctx, ox + 9.5, oy + 5.5, 1.5, 2, '#0f172a', s); // eye
  } else {
    // Down-facing hair tufts + face
    pxBox(ctx, ox + 3.5, oy + 4, 9, 4.5, '#fed7aa', '#0f172a', s);
    px(ctx, ox + 3.5, oy + 4, 1.8, 2.5, '#1e293b', s);
    px(ctx, ox + 10.7, oy + 4, 1.8, 2.5, '#1e293b', s);
    px(ctx, ox + 5.2, oy + 5.5, 1.6, 2, '#0f172a', s);
    px(ctx, ox + 9.2, oy + 5.5, 1.6, 2, '#0f172a', s);
    px(ctx, ox + 4.8, oy + 7.2, 1.2, 0.8, '#fb7185', s); // rosy cheek
    px(ctx, ox + 10, oy + 7.2, 1.2, 0.8, '#fb7185', s);
  }

  // Backpack (visible on up/left/right) & Trainer Vest
  if (dir === 'up') {
    pxBox(ctx, ox + 4, oy + 8.5, 8, 5, '#16a34a', '#0f172a', s); // green adventurer backpack
    px(ctx, ox + 5, oy + 9.5, 6, 1.5, '#fde047', s);
  } else {
    pxBox(ctx, ox + 4, oy + 8.5, 8, 4.8, '#2563eb', '#0f172a', s); // blue jacket
    px(ctx, ox + 6.5, oy + 8.5, 3, 4.8, '#f8fafc', s); // white tee
    px(ctx, ox + 5, oy + 8.5, 1, 4.5, '#16a34a', s); // backpack strap
    px(ctx, ox + 10, oy + 8.5, 1, 4.5, '#16a34a', s);
  }

  // Animated Arms
  pxBox(ctx, ox + 2, oy + 8.5 + step * 0.6, 2, 3.8, '#3b82f6', '#0f172a', s);
  pxBox(ctx, ox + 12, oy + 8.5 + (1 - step) * 0.6, 2, 3.8, '#3b82f6', '#0f172a', s);

  // Jeans & Shoes (walking stride)
  pxBox(ctx, ox + 4.5, oy + 13 + step * 0.8, 2.8, 2.8, '#1e293b', '#0f172a', s);
  pxBox(ctx, ox + 8.7, oy + 13 + (1 - step) * 0.8, 2.8, 2.8, '#1e293b', '#0f172a', s);
  px(ctx, ox + 4.5, oy + 15 + step * 0.8, 2.8, 1, '#ef4444', s); // red sneakers
  px(ctx, ox + 8.7, oy + 15 + (1 - step) * 0.8, 2.8, 1, '#ef4444', s);
  ctx.restore();
}

const npcSheet1 = new Image();
npcSheet1.src = '/static/OpenmonSpriteSet1.png';
const npcSheet2 = new Image();
npcSheet2.src = '/static/OpenmonSpriteSet2.png';

/**
 * Draw an authentic Pokemon-style human NPC from OpenmonSpriteSet1/2.
 * sheetIdx: 1 or 2
 * charIdx: 0..7 (0..3 top row, 4..7 bottom row)
 * dir: 'down' | 'left' | 'right' | 'up'
 * frame: 0, 1, 2
 */
export function drawNPCSprite(ctx, sheetIdx, charIdx, cx, cy, size = 40, dir = 'down', frame = 0) {
  const img = sheetIdx === 1 ? npcSheet1 : npcSheet2;
  if (!img.complete || img.naturalWidth === 0) {
    drawPlayerSprite(ctx, cx, cy, size, dir, frame);
    return;
  }
  const cellW = 18;
  const cellH = 26;
  const colGroup = charIdx % 4;
  const rowGroup = Math.floor(charIdx / 4);
  const dirMap = { down: 0, left: 1, right: 2, up: 3 };
  const dirRow = dirMap[dir] ?? 0;
  const animCol = frame % 3;
  const sx = (colGroup * 3 + animCol) * cellW;
  const sy = (rowGroup * 4 + dirRow) * cellH;
  const drawH = size * 1.15;
  const drawW = drawH * (cellW / cellH);

  ctx.save();
  // Ground shadow
  ctx.fillStyle = 'rgba(0,0,0,0.28)';
  ctx.beginPath();
  ctx.ellipse(cx, cy + drawH * 0.42, drawW * 0.42, drawH * 0.14, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(img, sx, sy, cellW, cellH, cx - drawW / 2, cy - drawH / 2, drawW, drawH);
  ctx.restore();
}
