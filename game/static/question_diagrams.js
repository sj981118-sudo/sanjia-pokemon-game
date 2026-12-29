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

  // 3. Unit 8: Fractions (only when a specific fraction M/N or equal split is asked)
  const fracMatch = q.match(/(\d+)\s*\/\s*(\d+)/);
  if (fracMatch) {
    const svg = svgFractionPie(parseInt(fracMatch[1], 10), parseInt(fracMatch[2], 10), `${fracMatch[1]}/${fracMatch[2]}`);
    if (svg) return svg;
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

  return '';
};
