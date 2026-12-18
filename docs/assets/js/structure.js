// Глава 3.4. «Каркас на стенде кручения» и «Путь оптимизатора».
// Данные — docs/assets/data/structure.json (models/scripts/structure.py).
(function () {
  const app = document.getElementById("st-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");
  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const sel = $("st-var");
    for (const [k, v] of Object.entries(D.variants)) sel.insertAdjacentHTML("beforeend", `<option value="${k}"${k === "decision" ? " selected" : ""}>${v.label}</option>`);

    function frame() {
      const V = D.variants[sel.value];
      const yaw = +$("st-yaw").value * Math.PI / 180, pitch = 22 * Math.PI / 180;
      const defOn = $("st-def").checked;
      $("st-yaw-v").textContent = $("st-yaw").value + "°";
      // увеличение деформации: наибольшее перемещение на экране ≈ 150 мм
      let umax = 0;
      for (const d of Object.values(V.disp)) umax = Math.max(umax, Math.hypot(...d));
      const amp = defOn && umax > 0 ? 150 / umax : 0;
      const P = {};
      for (const [n, c] of Object.entries(V.nodes)) {
        const d = V.disp[n];
        const x = c[0] - 1400 + amp * d[0], y = c[1] + amp * d[1], z = c[2] + amp * d[2];
        const X = x * Math.cos(yaw) - y * Math.sin(yaw), Y = x * Math.sin(yaw) + y * Math.cos(yaw);
        P[n] = [X, -(z * Math.cos(pitch)) + Y * Math.sin(pitch), Y];
      }
      const xs = Object.values(P).map(p => p[0]), ys = Object.values(P).map(p => p[1]);
      const x0 = Math.min(...xs) - 60, y0 = Math.min(...ys) - 60, w = Math.max(...xs) - x0 + 60, h = Math.max(...ys) - y0 + 60;
      let g = "";
      for (const [a, b, nm] of V.truss) {
        const cls = (nm === "windscreen" || nm === "backlight") ? "st-glass" : "st-sheet";
        g += `<line x1="${P[a][0]}" y1="${P[a][1]}" x2="${P[b][0]}" y2="${P[b][1]}" class="${cls}"/>`;
      }
      const emax = Math.max(...V.members.map(m => m.e));
      const mem = V.members.map(m => ({ ...m, depth: (P[m.a][2] + P[m.b][2]) / 2 })).sort((p, q) => q.depth - p.depth);
      for (const m of mem) {
        const s = emax > 0 ? Math.sqrt(m.e / emax) : 0;     // корень — чтобы видны были и средние значения
        const col = `hsl(${(1 - s) * 210}, ${40 + 50 * s}%, ${55 - 10 * s}%)`;
        g += `<line x1="${P[m.a][0]}" y1="${P[m.a][1]}" x2="${P[m.b][0]}" y2="${P[m.b][1]}" stroke="${col}" stroke-width="${10 + 18 * s}" stroke-linecap="round"><title>${D.group_names[m.g] || m.g}</title></line>`;
      }
      for (const n of ["twL", "twR"]) g += `<circle cx="${P[n][0]}" cy="${P[n][1]}" r="28" class="st-load"><title>нагрузка: стакан стойки</title></circle>`;
      for (const n of ["rsL", "rsR"]) g += `<rect x="${P[n][0] - 26}" y="${P[n][1] - 26}" width="52" height="52" class="st-fix"><title>опора: чашка задней пружины</title></rect>`;
      const svg = $("st-svg");
      svg.setAttribute("viewBox", `${x0} ${y0} ${w} ${h}`);
      svg.innerHTML = g;
      const k = V.k / 1000;
      const ok = V.k >= D.target ? "в цели" : (V.k >= D.threshold ? "в пороге" : "<b class=\"oc-bad\">ниже порога</b>");
      $("st-out").innerHTML = `Кручение ${fmt(k, 1)} кН·м/° — ${ok} R-STR-01 (цель ${fmt(D.target / 1000)}, порог ${fmt(D.threshold / 1000)}) · ` +
        `изгиб ${fmt(V.kb / 1000, 1)} кН/мм · масса каркаса ${fmt(V.mass)} кг` +
        (sel.value === "ref2101" ? " (одни коробки, без листов)" : ` (бюджет ${fmt(D.mass.allow)} кг)`) +
        `<br>Цвет и толщина — энергия деформации на мм длины: красное работает, синее почти не нагружено. Голубые штрихи — стёкла, серые — стальные листы.`;
    }

    function hist() {
      const H = D.history, W = 900, Ht = 340, l = 70, r = 20, t = 20, b = 50;
      const mmin = Math.min(...H.map(h => h.mass), D.mass.allow) - 5, mmax = Math.max(...H.map(h => h.mass)) + 5;
      const kmax = Math.max(...H.map(h => h.k), D.target) / 1000 + 2;
      const X = m => l + (m - mmin) / (mmax - mmin) * (W - l - r), Y = k => Ht - b - k / 1000 / kmax * (Ht - t - b);
      let g = "";
      for (let kk = 0; kk <= kmax; kk += 5) g += `<line x1="${l}" x2="${W - r}" y1="${Y(kk * 1000)}" y2="${Y(kk * 1000)}" class="st-grid"/><text x="${l - 8}" y="${Y(kk * 1000) + 5}" text-anchor="end" class="st-lbl">${kk}</text>`;
      for (let m = Math.ceil(mmin / 10) * 10; m <= mmax; m += 10) g += `<text x="${X(m)}" y="${Ht - b + 22}" text-anchor="middle" class="st-lbl">${m}</text>`;
      g += `<text x="${(l + W) / 2}" y="${Ht - 6}" text-anchor="middle" class="st-lbl">масса каркаса, кг</text>`;
      g += `<text x="16" y="${(t + Ht - b) / 2}" text-anchor="middle" class="st-lbl" transform="rotate(-90 16 ${(t + Ht - b) / 2})">кН·м/°</text>`;
      for (const [v, nm] of [[D.target, "цель"], [D.threshold, "порог"]]) g += `<line x1="${l}" x2="${W - r}" y1="${Y(v)}" y2="${Y(v)}" class="ae-lim"/><text x="${l + 6}" y="${Y(v) - 6}" class="st-lbl">${nm} ${fmt(v / 1000)}</text>`;
      g += `<line x1="${X(D.mass.allow)}" x2="${X(D.mass.allow)}" y1="${t}" y2="${Ht - b}" class="ae-lim"/><text x="${X(D.mass.allow) + 6}" y="${t + 14}" class="st-lbl">бюджет ${D.mass.allow} кг</text>`;
      g += `<polyline points="${H.map(h => X(h.mass) + "," + Y(h.k)).join(" ")}" class="st-path"/>`;
      for (const h of H) {
        const sheet = h.step > 0 && /мм$|панель|крыша/.test(h.what) && !/стенка|сечение/.test(h.what);
        g += `<circle cx="${X(h.mass)}" cy="${Y(h.k)}" r="${sheet ? 7 : 4.5}" class="${sheet ? "st-pt-sheet" : "st-pt"}"><title>${h.step}. ${h.what}: ${fmt(h.k / 1000, 1)} кН·м/°, ${fmt(h.mass)} кг</title></circle>`;
      }
      $("st-hist").setAttribute("viewBox", `0 0 ${W} ${Ht}`);
      $("st-hist").innerHTML = g;
    }
    app.querySelectorAll("input, select").forEach(i => i.addEventListener("input", frame));
    frame();
    if ($("st-hist")) hist();
  });
})();
