// Глава 4.1. «Стойка на ходу»: вид спереди на переднюю подвеску, ход колеса, центр крена.
// Данные — docs/assets/data/suspension.json (models/scripts/suspension.py).
(function () {
  const app = document.getElementById("su-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => (Math.abs(x) < 0.5 * Math.pow(10, -d) ? 0 : x).toFixed(d).replace(".", ",").replace("-", "−");
  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const rows = D.front, G = D.geom, sl = $("su-dz");
    sl.min = rows[0].dz; sl.max = rows[rows.length - 1].dz; sl.step = rows[1].dz - rows[0].dz; sl.value = 0;
    function draw() {
      const dz = +sl.value, i = rows.findIndex(x => x.dz === dz), R = rows[i], p = R.pts;
      $("su-dz-v").textContent = (dz > 0 ? "+" : "") + dz;
      // вид спереди: y (от оси машины) вправо, z вверх; кузов движется вместе с T, земля — на z = 0 относительно колеса
      const W = 520, H = 440, ox = 30, sc = 0.5, zg = H - 80;
      const X = y => ox + y * sc, Y = z => zg - z * sc;
      const T0 = [G.T[1], G.T[2]];
      // кузов неподвижен, дорога ходит под колесом: земля — на высоте пятна контакта
      const zG = p.CP[2];
      let g = `<line x1="0" x2="${W}" y1="${Y(zG)}" y2="${Y(zG)}" class="su-ground"/>`;
      g += `<line x1="${X(0)}" x2="${X(0)}" y1="10" y2="${Y(zG)}" class="st-grid"/><text x="${X(0) + 4}" y="22" class="st-lbl">ось машины</text><text x="${X((T0[0] + 650) / 2) + 14}" y="${Y(600)}" class="st-lbl">стойка</text>`;
      // лонжерон (стенка гл. 3.4) — для масштаба
      g += `<rect x="${X(G.rail_y - 80)}" y="${Y(470)}" width="${80 * sc}" height="${140 * sc}" class="su-rail"/><text x="${X(G.rail_y - 40)}" y="${Y(470) - 6}" text-anchor="middle" class="st-lbl">лонжерон</text>`;
      // колесо: прямоугольник шины в плоскости y-z, наклонённый на развал
      const wc = p.WC, cam = R.camber * Math.PI / 180, rr = G.r_free, hw = G.width / 2;
      const ux = [Math.cos(cam), -Math.sin(cam)];   // ось колеса в виде спереди; развал «−» — верх колеса внутрь
      const uz = [Math.sin(cam), Math.cos(cam)];
      const c = [wc[1], wc[2]];
      const cor = [[-hw, -rr], [hw, -rr], [hw, rr], [-hw, rr]].map(([a, b]) => [c[0] + a * ux[0] + b * uz[0], c[1] + a * ux[1] + b * uz[1]]);
      g += `<polygon points="${cor.map(q => X(q[0]) + "," + Y(q[1])).join(" ")}" class="su-tyre"/>`;
      // точки в системе кузова (z − dz для подвижных; T и шарниры рычага — кузовные)
      const B = q => [q[1], q[2]];
      const P1 = G.P1, P2 = G.P2, BJ = p.BJ;
      const Q = [P1[1] + (P2[1] - P1[1]) * (BJ[0] - P1[0]) / (P2[0] - P1[0]), P1[2] + (P2[2] - P1[2]) * (BJ[0] - P1[0]) / (P2[0] - P1[0])];
      const T = [G.T[1], G.T[2]], S = B(p.S), bj = B(BJ), tro = B(p.TRo), tri = [G.TRi[1], G.TRi[2]], cp = B(p.CP);
      const ln = (a, b, cl) => `<line x1="${X(a[0])}" y1="${Y(a[1])}" x2="${X(b[0])}" y2="${Y(b[1])}" class="${cl}"/>`;
      // линии центра крена: продолжение рычага и перпендикуляр к стойке → мгновенный центр → пятно
      const d1 = [bj[0] - Q[0], bj[1] - Q[1]], ds = [T[0] - S[0], T[1] - S[1]], n2 = [-ds[1], ds[0]];
      const det = d1[0] * -n2[1] - (-n2[0]) * d1[1];
      if (Math.abs(det) > 1e-9) {
        const rx = T[0] - Q[0], ry = T[1] - Q[1];
        const t1 = (rx * -n2[1] - (-n2[0]) * ry) / det;
        const IC = [Q[0] + t1 * d1[0], Q[1] + t1 * d1[1]];
        const rc = [0, R.rc + zG];
        if (Math.abs(IC[0]) < 6000) { g += ln(Q, IC, "su-aux") + ln(T, IC, "su-aux"); }
        g += ln(cp, rc, "su-aux");
        g += `<circle cx="${X(0)}" cy="${Y(rc[1])}" r="6" class="su-rc"/><text x="${X(0) + 10}" y="${Y(rc[1]) + 5}" class="st-lbl">ЦК ${fmt(R.rc)} мм</text>`;
      }
      g += ln(Q, bj, "su-arm") + ln(T, S, "su-strut") + ln(S, bj, "su-knuckle") + ln(tri, tro, "su-tie");
      for (const [q, n] of [[T, "T"], [bj, "шаровая"], [Q, ""], [tro, ""], [tri, "рейка"]]) {
        g += `<circle cx="${X(q[0])}" cy="${Y(q[1])}" r="4" class="su-pt"/>`;
        if (n) g += `<text x="${X(q[0]) + (n === "рейка" ? -8 : 8)}" y="${Y(q[1]) - 8}" text-anchor="${n === "рейка" ? "end" : "start"}" class="st-lbl">${n}</text>`;
      }
      $("su-svg").setAttribute("viewBox", `0 0 ${W} ${H}`);
      $("su-svg").innerHTML = g;
      // график: развал и схождение по ходу
      const W2 = 330, H2 = 440, l = 52, r = 12, t = 30, b = 50;
      const dmin = rows[0].dz, dmax = rows[rows.length - 1].dz;
      const yA = z => t + (1 - (z - dmin) / (dmax - dmin)) * (H2 - t - b);
      const xC = c => l + (c + 2.5) / 5 * (W2 - l - r);
      let h = "";
      for (let c = -2; c <= 2; c += 1) h += `<line x1="${xC(c)}" x2="${xC(c)}" y1="${t}" y2="${H2 - b}" class="st-grid"/><text x="${xC(c)}" y="${H2 - b + 18}" text-anchor="middle" class="st-lbl">${fmt(c)}</text>`;
      for (let z = -90; z <= 80; z += 30) h += `<text x="${l - 6}" y="${yA(z) + 5}" text-anchor="end" class="st-lbl">${z > 0 ? "+" : ""}${z}</text>`;
      h += `<text x="${(l + W2) / 2}" y="${H2 - 12}" text-anchor="middle" class="st-lbl">угол, °</text>`;
      h += `<text x="14" y="${yA(0)}" text-anchor="middle" class="st-lbl" transform="rotate(-90 14 ${yA(0)})">ход колеса, мм (+ сжатие)</text>`;
      h += `<polyline points="${rows.map(x => xC(x.camber) + "," + yA(x.dz)).join(" ")}" class="su-cam"/>`;
      h += `<polyline points="${rows.map(x => xC(x.toe * 5) + "," + yA(x.dz)).join(" ")}" class="su-toe"/>`;
      h += `<text x="${l + 4}" y="${t + 4}" class="st-lbl" fill="#d84315" style="fill:#d84315">развал</text><text x="${W2 - r - 4}" y="${t + 4}" text-anchor="end" class="st-lbl" style="fill:#26a69a">схождение ×5</text>`;
      h += `<line x1="${l}" x2="${W2 - r}" y1="${yA(dz)}" y2="${yA(dz)}" class="ae-lim"/>`;
      h += `<circle cx="${xC(R.camber)}" cy="${yA(dz)}" r="5" class="su-cam-pt"/><circle cx="${xC(R.toe * 5)}" cy="${yA(dz)}" r="5" class="su-toe-pt"/>`;
      $("su-chart").setAttribute("viewBox", `0 0 ${W2} ${H2}`);
      $("su-chart").innerHTML = h;
      $("su-out").innerHTML = `Ход ${dz > 0 ? "+" : ""}${dz} мм · развал <b>${fmt(R.camber, 2)}°</b> · схождение <b>${fmt(R.toe, 3)}°</b> · ` +
        `центр крена <b>${fmt(R.rc)} мм</b> · обкат ${fmt(R.scrub)} мм · продольный наклон ${fmt(R.caster, 1)}° · поперечный ${fmt(R.kpi, 1)}° · ` +
        `передаточное число пружины ${fmt(R.mr, 2)}`;
    }
    sl.addEventListener("input", draw);
    draw();
  });
})();
