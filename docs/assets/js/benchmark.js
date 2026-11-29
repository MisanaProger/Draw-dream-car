(function () {
  const app = document.getElementById("bm-app");
  if (!app) return;
  const AX = {
    mass: "Снаряжённая масса, кг",
    kw_t: "Удельная мощность, кВт/т",
    t100: "Разгон 0–100 км/ч, с",
    trunk: "Багажник, л",
    clearance: "Клиренс, мм",
    footprint: "Площадь L×W, м²",
    fuel: "Расход, л/100 км",
    cxa: "CₓA по Vmax, м²"
  };
  const $ = (s) => app.querySelector(s);
  const fmt = (v) => (Math.round(v * 100) / 100).toLocaleString("ru-RU");
  ["#bm-x", "#bm-y"].forEach((sel, i) => {
    $(sel).innerHTML = Object.entries(AX).map(([k, t]) => `<option value="${k}">${t}</option>`).join("");
    $(sel).value = i ? "t100" : "kw_t";
  });

  fetch(app.dataset.src).then(r => r.json()).then(pts => {
    function draw() {
      const xk = $("#bm-x").value, yk = $("#bm-y").value;
      const P = pts.filter(p => p[xk] != null && p[yk] != null);
      const W = 560, H = 340, L = 60, R = 20, T = 20, B = 48;
      const xs = P.map(p => p[xk]), ys = P.map(p => p[yk]);
      const nice = (a, b) => {
        const d = (b - a) || Math.abs(a) || 1;
        const raw = d * 1.24 / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
        const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(st => st >= raw);
        const lo = Math.floor((a - d * 0.12) / step) * step, hi = Math.ceil((b + d * 0.12) / step) * step;
        return [lo, hi, step];
      };
      const [x0, x1, xst] = nice(Math.min(...xs), Math.max(...xs));
      const [y0, y1, yst] = nice(Math.min(...ys), Math.max(...ys));
      const sx = v => L + (v - x0) / (x1 - x0) * (W - L - R);
      const sy = v => H - B - (v - y0) / (y1 - y0) * (H - T - B);
      let svg = `<line class="axis" x1="${L}" y1="${H - B}" x2="${W - R}" y2="${H - B}"/><line class="axis" x1="${L}" y1="${T}" x2="${L}" y2="${H - B}"/>`;
      for (let xv = x0; xv <= x1 + xst / 2; xv += xst)
        svg += `<line class="guide" x1="${sx(xv)}" y1="${T}" x2="${sx(xv)}" y2="${H - B}"/><text class="lbl" x="${sx(xv)}" y="${H - B + 16}" text-anchor="middle">${fmt(xv)}</text>`;
      for (let yv = y0; yv <= y1 + yst / 2; yv += yst)
        svg += `<line class="guide" x1="${L}" y1="${sy(yv)}" x2="${W - R}" y2="${sy(yv)}"/><text class="lbl" x="${L - 6}" y="${sy(yv) + 4}" text-anchor="end">${fmt(yv)}</text>`;
      svg += `<text class="lbl" x="${(L + W - R) / 2}" y="${H - 8}" text-anchor="middle">${AX[xk]}</text>`;
      svg += `<text class="lbl" transform="translate(14 ${(T + H - B) / 2}) rotate(-90)" text-anchor="middle">${AX[yk]}</text>`;
      const placed = P.map(p => ({ x0: sx(p[xk]) - 7, x1: sx(p[xk]) + 7, y0: sy(p[yk]) - 7, y1: sy(p[yk]) + 7 }));
      const hit = b => b.x0 < L || b.x1 > W - R || b.y0 < T - 4 ||
        placed.some(q => b.x0 < q.x1 && b.x1 > q.x0 && b.y0 < q.y1 && b.y1 > q.y0);
      P.forEach(p => {
        const cls = p.target ? "bm-target" : p.ref ? "bm-ref" : "bm-pt";
        const x = sx(p[xk]), y = sy(p[yk]);
        const label = p.short || p.name, w = label.length * 6.3;
        const cand = [[9, -8, "start"], [-9, -8, "end"], [9, 16, "start"], [-9, 16, "end"], [10, 4, "start"], [-10, 4, "end"], [-w / 2, -12, "start"], [-w / 2, 22, "start"]];
        const boxOf = ([dx, dy, a]) => {
          const lx = x + dx, ly = y + dy;
          return a === "start" ? { x0: lx, x1: lx + w, y0: ly - 10, y1: ly + 2, lx, ly, a } : { x0: lx - w, x1: lx, y0: ly - 10, y1: ly + 2, lx, ly, a };
        };
        let b = cand.map(boxOf).find(bb => !hit(bb)) || boxOf(cand[0]);
        placed.push(b);
        const lx = b.lx, ly = b.ly, right = b.a === "start";
        svg += p.target
          ? `<rect class="${cls}" x="${x - 6}" y="${y - 6}" width="12" height="12" transform="rotate(45 ${x} ${y})"/>`
          : `<circle class="${cls}" cx="${x}" cy="${y}" r="6"/>`;
        svg += `<text class="bm-lbl" x="${lx}" y="${ly}" text-anchor="${right ? "start" : "end"}"><title>${p.name}</title>${label}</text>`;
      });
      $("#bm-plot").innerHTML = svg;
      const miss = pts.filter(p => p[xk] == null || p[yk] == null).map(p => p.name);
      $("#bm-note").textContent = miss.length ? "Нет данных для осей: " + miss.join(", ") + "." : "";
    }
    $("#bm-x").addEventListener("change", draw);
    $("#bm-y").addEventListener("change", draw);
    draw();
  });
})();
