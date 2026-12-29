// Strictly question-meaning-matched SVG diagrams (only shown when the question genuinely needs a visual figure)
window.renderQuestionDiagram = function (qText, metaText) {
  const q = String(qText || '');

  // Helper: Fraction Pie SVG (only when a specific M/N fraction is in the question)
  function svgFractionPie(num, den, label) {
    if (den < 2 || den > 16 || num < 1 || num > den) return '';
    const cx = 44, cy = 44, r = 34;
    let slices = '';
    for (let i = 0; i < den; i++) {
      const a1 = (Math.PI * 2 * i) / den - Math.PI / 2;
      const a2 = (Math.PI * 2 * (i + 1)) / den - Math.PI / 2;
      const x1 = (cx + r * Math.cos(a1)).toFixed(1);
      const y1 = (cy + r * Math.sin(a1)).toFixed(1);
      const x2 = (cx + r * Math.cos(a2)).toFixed(1);
      const y2 = (cy + r * Math.sin(a2)).toFixed(1);
      const large = (a2 - a1) > Math.PI ? 1 : 0;
      const fill = i < num ? '#f59e0b' : '#e2e8f0';
      slices += `<path d="M${cx},${cy} L${x1},${y1} A${r},${r} 0 ${large},1 ${x2},${y2} Z" fill="${fill}" stroke="#1e293b" stroke-width="1.5"/>`;
    }
    return `<svg width="160" height="88" viewBox="0 0 160 88" xmlns="http://www.w3.org/2000/svg">
      ${slices}
      <text x="92" y="42" font-size="13" font-weight="800" fill="#0f172a">平分成 ${den} 份</text>
      <text x="92" y="60" font-size="12" font-weight="700" fill="#b45309">${label || `塗色 ${num} 份`}</text>
    </svg>`;
  }

  // 1. Unit 9: Circle (only when the question explicitly asks about circle geometry or specific circle figures)
  if (/正方形紙盒|邊長是\s*30/.test(q)) {
    return `<svg width="175" height="90" viewBox="0 0 175 90" xmlns="http://www.w3.org/2000/svg">
      <rect x="20" y="10" width="66" height="66" fill="#fef3c7" stroke="#b45309" stroke-width="2.5"/>
      <circle cx="53" cy="43" r="32" fill="#fbbf24" stroke="#dc2626" stroke-width="2"/>
      <line x1="53" y1="43" x2="85" y2="43" stroke="#1d4ed8" stroke-width="2.5"/>
      <circle cx="53" cy="43" r="3" fill="#0f172a"/>
      <text x="96" y="34" font-size="12" font-weight="800" fill="#0f172a">正方形邊長 = 30cm</text>
      <text x="96" y="54" font-size="12" font-weight="700" fill="#1d4ed8">半徑 = ?</text>
    </svg>`;
  }
  if (/氣球拱門/.test(q)) {
    return `<svg width="190" height="76" viewBox="0 0 190 76" xmlns="http://www.w3.org/2000/svg">
      <path d="M12,64 A24,24 0 0,1 60,64" fill="none" stroke="#ef4444" stroke-width="6"/>
      <path d="M68,64 A24,24 0 0,1 116,64" fill="none" stroke="#f59e0b" stroke-width="6"/>
      <path d="M124,64 A24,24 0 0,1 172,64" fill="none" stroke="#3b82f6" stroke-width="6"/>
      <line x1="36" y1="64" x2="60" y2="64" stroke="#0f172a" stroke-width="2"/>
      <text x="36" y="56" font-size="10" font-weight="800" fill="#0f172a">r=1m</text>
      <line x1="12" y1="70" x2="172" y2="70" stroke="#0f172a" stroke-width="1.5" stroke-dasharray="3,2"/>
    </svg>`;
  }
  if (/圓心|圓周|半徑|直徑/.test(q)) {
    const dMatch = q.match(/直徑\s*(\d+)\s*(公分|公尺)/);
    const rMatch = q.match(/半徑\s*(\d+)\s*(公分|公尺)/);
    const dTxt = dMatch ? `直徑 ${dMatch[1]}${dMatch[2] === '公尺' ? 'm' : 'cm'}` : '直徑';
    const rTxt = rMatch ? `半徑 ${rMatch[1]}${rMatch[2] === '公尺' ? 'm' : 'cm'}` : '半徑';
    return `<svg width="185" height="90" viewBox="0 0 185 90" xmlns="http://www.w3.org/2000/svg">
      <circle cx="48" cy="45" r="35" fill="#e0f2fe" stroke="#0284c7" stroke-width="2.5"/>
      <line x1="13" y1="45" x2="83" y2="45" stroke="#dc2626" stroke-width="2" stroke-dasharray="4,2"/>
      <line x1="48" y1="45" x2="73" y2="20" stroke="#16a34a" stroke-width="2.5"/>
      <circle cx="48" cy="45" r="3.5" fill="#0f172a"/>
      <text x="94" y="26" font-size="11" font-weight="800" fill="#0f172a">● 圓心</text>
      <text x="94" y="44" font-size="11" font-weight="800" fill="#16a34a">／ ${rTxt}</text>
      <text x="94" y="62" font-size="11" font-weight="800" fill="#dc2626">― ${dTxt}</text>
      <text x="94" y="79" font-size="11" font-weight="700" fill="#0284c7">◯ 外圍：圓周</text>
    </svg>`;
  }

  // 2. Unit 5: Angles, Squares, Rectangles (only when geometry/dimensions are directly relevant)
  if (/銳角|鈍角|直角|頂點|角的兩邊/.test(q)) {
    return `<svg width="210" height="78" viewBox="0 0 210 78" xmlns="http://www.w3.org/2000/svg">
      <polyline points="18,16 18,54 56,54" fill="none" stroke="#0284c7" stroke-width="3"/>
      <rect x="18" y="44" width="10" height="10" fill="none" stroke="#ef4444" stroke-width="1.5"/>
      <circle cx="18" cy="54" r="3.5" fill="#ef4444"/>
      <text x="16" y="70" font-size="11" font-weight="800" fill="#0284c7">直角</text>
      <polyline points="108,22 86,54 124,54" fill="none" stroke="#16a34a" stroke-width="3"/>
      <circle cx="86" cy="54" r="3.5" fill="#ef4444"/>
      <text x="86" y="70" font-size="11" font-weight="800" fill="#16a34a">銳角(&lt;直角)</text>
      <polyline points="146,24 164,54 198,54" fill="none" stroke="#d97706" stroke-width="3"/>
      <circle cx="164" cy="54" r="3.5" fill="#ef4444"/>
      <text x="150" y="70" font-size="11" font-weight="800" fill="#d97706">鈍角(&gt;直角)</text>
    </svg>`;
  }
  if (/長\s*\d+\s*公分、寬\s*\d+\s*公分/.test(q)) {
    const m = q.match(/長\s*(\d+)\s*公分、寬\s*(\d+)\s*公分/);
    return `<svg width="185" height="80" viewBox="0 0 185 80" xmlns="http://www.w3.org/2000/svg">
      <rect x="16" y="16" width="76" height="46" fill="#dbeafe" stroke="#1d4ed8" stroke-width="2.5"/>
      <text x="38" y="12" font-size="11" font-weight="800" fill="#1d4ed8">${m[1]} cm</text>
      <text x="98" y="42" font-size="11" font-weight="800" fill="#1d4ed8">${m[2]} cm</text>
    </svg>`;
  }

  // 3. Unit 8: Fractions (render ALL unique valid M/N fractions in the question side-by-side!)
  const fracMatches = Array.from(q.matchAll(/(\d+)\s*\/\s*(\d+)/g));
  if (fracMatches.length > 0) {
    const seen = new Set();
    const svgs = [];
    for (const m of fracMatches) {
      const key = `${m[1]}/${m[2]}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const svg = svgFractionPie(parseInt(m[1], 10), parseInt(m[2], 10), key);
      if (svg) svgs.push(svg);
      if (svgs.length >= 3) break;
    }
    if (svgs.length > 0) {
      return `<div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center;align-items:center;">${svgs.join('')}</div>`;
    }
  }
  const splitMatch = q.match(/平分成\s*(\d+)\s*[份段片塊].*?(\d+)\s*[份段片塊]/);
  if (splitMatch) {
    const svg = svgFractionPie(parseInt(splitMatch[2], 10), parseInt(splitMatch[1], 10), `${splitMatch[2]}/${splitMatch[1]}`);
    if (svg) return svg;
  }

  // 4. Unit 7: Only when question specifically refers to a measuring cup (量杯)
  if (/量杯/.test(q)) {
    return `<svg width="180" height="84" viewBox="0 0 180 84" xmlns="http://www.w3.org/2000/svg">
      <path d="M22,12 L26,72 L66,72 L70,12 Z" fill="#f8fafc" stroke="#334155" stroke-width="2.5"/>
      <path d="M25,36 L26,72 L66,72 L67,36 Z" fill="#38bdf8" opacity="0.75"/>
      <line x1="30" y1="22" x2="42" y2="22" stroke="#0f172a" stroke-width="1.5"/>
      <line x1="30" y1="38" x2="45" y2="38" stroke="#0f172a" stroke-width="1.5"/>
      <line x1="30" y1="54" x2="42" y2="54" stroke="#0f172a" stroke-width="1.5"/>
      <text x="80" y="34" font-size="12" font-weight="800" fill="#0284c7">1 公升 (L)</text>
      <text x="80" y="54" font-size="12" font-weight="800" fill="#0f172a">= 1000 毫升 (mL)</text>
    </svg>`;
  }

  // 5. Chinese Picture-Based Comprehension (【看圖回答】) - strictly matched to each question!
  if (/【看圖回答】.*蒲公英與風車/.test(q)) {
    return `<svg width="200" height="86" viewBox="0 0 200 86" xmlns="http://www.w3.org/2000/svg">
      <rect width="200" height="86" rx="8" fill="#e0f2fe"/>
      <path d="M12,26 Q42,16 74,26" fill="none" stroke="#38bdf8" stroke-width="2.5"/>
      <path d="M18,38 Q48,28 84,38" fill="none" stroke="#7dd3fc" stroke-width="2"/>
      <!-- Pinwheel -->
      <line x1="145" y1="36" x2="145" y2="80" stroke="#78350f" stroke-width="3"/>
      <polygon points="145,36 131,20 145,24" fill="#ef4444"/>
      <polygon points="145,36 161,22 157,36" fill="#facc15"/>
      <polygon points="145,36 159,52 145,48" fill="#22c55e"/>
      <polygon points="145,36 129,50 133,36" fill="#3b82f6"/>
      <circle cx="145" cy="36" r="3" fill="#fff"/>
      <!-- Floating dandelion seeds -->
      <circle cx="62" cy="54" r="2.5" fill="#fff"/><line x1="62" y1="54" x2="62" y2="62" stroke="#64748b" stroke-width="1"/>
      <circle cx="96" cy="22" r="2.5" fill="#fff"/><line x1="96" y1="22" x2="96" y2="30" stroke="#64748b" stroke-width="1"/>
      <circle cx="112" cy="48" r="2.5" fill="#fff"/><line x1="112" y1="48" x2="112" y2="56" stroke="#64748b" stroke-width="1"/>
    </svg>`;
  }
  if (/【看圖回答】.*塑膠瓶蓋/.test(q)) {
    return `<svg width="200" height="86" viewBox="0 0 200 86" xmlns="http://www.w3.org/2000/svg">
      <rect width="200" height="86" rx="8" fill="#fef3c7"/>
      <rect y="58" width="200" height="28" fill="#fde68a"/>
      <!-- Blue plastic bottle cap on crab's back -->
      <rect x="64" y="24" width="38" height="24" rx="4" fill="#2563eb" stroke="#1e3a8a" stroke-width="2"/>
      <line x1="72" y1="24" x2="72" y2="48" stroke="#60a5fa" stroke-width="1.5"/>
      <line x1="82" y1="24" x2="82" y2="48" stroke="#60a5fa" stroke-width="1.5"/>
      <line x1="92" y1="24" x2="92" y2="48" stroke="#60a5fa" stroke-width="1.5"/>
      <!-- Hermit crab body & legs -->
      <circle cx="106" cy="48" r="11" fill="#ef4444"/>
      <circle cx="110" cy="38" r="2.5" fill="#0f172a"/><circle cx="117" cy="38" r="2.5" fill="#0f172a"/>
      <line x1="96" y1="56" x2="88" y2="66" stroke="#dc2626" stroke-width="2.5"/>
      <line x1="106" y1="58" x2="104" y2="67" stroke="#dc2626" stroke-width="2.5"/>
      <line x1="115" y1="55" x2="124" y2="64" stroke="#dc2626" stroke-width="2.5"/>
      <text x="128" y="34" font-size="11" font-weight="800" fill="#1e3a8a">塑膠瓶蓋殼</text>
    </svg>`;
  }
  if (/【看圖回答】.*左邊是翠綠高山、右邊是藍色大海/.test(q)) {
    return `<svg width="200" height="86" viewBox="0 0 200 86" xmlns="http://www.w3.org/2000/svg">
      <rect width="200" height="86" rx="8" fill="#bae6fd"/>
      <polygon points="0,86 42,16 88,86" fill="#15803d"/>
      <polygon points="36,86 72,26 112,86" fill="#22c55e"/>
      <rect x="96" y="52" width="104" height="34" fill="#0284c7"/>
      <path d="M104,64 Q122,58 140,64 T176,64" fill="none" stroke="#e0f2fe" stroke-width="2"/>
      <circle cx="164" cy="22" r="11" fill="#fde047"/>
    </svg>`;
  }
  if (/【看圖回答】.*木架上的長長鞦韆與白色百合花/.test(q)) {
    return `<svg width="200" height="86" viewBox="0 0 200 86" xmlns="http://www.w3.org/2000/svg">
      <rect width="200" height="86" rx="8" fill="#dcfce7"/>
      <line x1="44" y1="10" x2="26" y2="78" stroke="#78350f" stroke-width="5"/>
      <line x1="106" y1="10" x2="124" y2="78" stroke="#78350f" stroke-width="5"/>
      <line x1="40" y1="12" x2="110" y2="12" stroke="#78350f" stroke-width="5"/>
      <line x1="62" y1="12" x2="62" y2="60" stroke="#dc2626" stroke-width="2"/>
      <line x1="88" y1="12" x2="88" y2="60" stroke="#dc2626" stroke-width="2"/>
      <rect x="54" y="60" width="42" height="6" fill="#f59e0b"/>
      <!-- White lily flowers -->
      <circle cx="154" cy="36" r="10" fill="#fff" stroke="#16a34a" stroke-width="1.5"/>
      <circle cx="154" cy="36" r="3" fill="#facc15"/>
      <circle cx="172" cy="52" r="9" fill="#fff" stroke="#16a34a" stroke-width="1.5"/>
      <circle cx="172" cy="52" r="2.5" fill="#facc15"/>
    </svg>`;
  }
  if (/【看圖回答】.*圓形藍底白圖案的交通標誌/.test(q)) {
    return `<svg width="160" height="86" viewBox="0 0 160 86" xmlns="http://www.w3.org/2000/svg">
      <circle cx="80" cy="43" r="36" fill="#1d4ed8" stroke="#ffffff" stroke-width="3"/>
      <!-- Pedestrian silhouette -->
      <circle cx="80" cy="21" r="5" fill="#fff"/>
      <line x1="80" y1="26" x2="80" y2="44" stroke="#fff" stroke-width="4" stroke-linecap="round"/>
      <line x1="80" y1="31" x2="70" y2="40" stroke="#fff" stroke-width="3" stroke-linecap="round"/>
      <line x1="80" y1="31" x2="90" y2="39" stroke="#fff" stroke-width="3" stroke-linecap="round"/>
      <line x1="80" y1="44" x2="72" y2="57" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/>
      <line x1="80" y1="44" x2="88" y2="57" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/>
      <!-- Crosswalk stripes -->
      <rect x="58" y="61" width="9" height="4" fill="#fff"/>
      <rect x="75" y="61" width="9" height="4" fill="#fff"/>
      <rect x="92" y="61" width="9" height="4" fill="#fff"/>
    </svg>`;
  }
  if (/【看圖回答】.*透過平板電腦視訊一起舉杯祝福/.test(q)) {
    return `<svg width="200" height="86" viewBox="0 0 200 86" xmlns="http://www.w3.org/2000/svg">
      <rect width="200" height="86" rx="8" fill="#1e1b4b"/>
      <circle cx="28" cy="24" r="14" fill="#fde047"/>
      <!-- Tablet showing Dad on video call -->
      <rect x="66" y="14" width="68" height="58" rx="6" fill="#334155" stroke="#94a3b8" stroke-width="2"/>
      <rect x="72" y="20" width="56" height="42" rx="3" fill="#38bdf8"/>
      <circle cx="100" cy="34" r="9" fill="#fde68a"/>
      <path d="M84,60 Q100,46 116,60" fill="#1d4ed8"/>
      <text x="142" y="42" font-size="11" font-weight="800" fill="#fef08a">📱 視訊團圓</text>
      <text x="142" y="58" font-size="11" font-weight="700" fill="#fda4af">❤️ 跨海祝福</text>
    </svg>`;
  }

  return '';
};
