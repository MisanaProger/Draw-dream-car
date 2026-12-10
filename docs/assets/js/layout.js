// Глава 2.2. «Компоновка в разрезе»: зоны под полом и что в них лежит у каждого варианта семейства.
// Числа считает models/scripts/vehicle_layout.py; данные — docs/assets/data/layout.json.
(function () {
  const app = document.getElementById("ly-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");

  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const X0 = D.lf + 150, H = 1700;                 // передний край машины — слева
    const sx = (x) => X0 + x, sz = (z) => H - z;
    const rect = (x0, x1, z0, z1, cls, extra = "") =>
      `<rect x="${sx(x0)}" y="${sz(z1)}" width="${x1 - x0}" height="${z1 - z0}" class="${cls}" ${extra}/>`;
    const circ = (x, z, r, cls) => `<circle cx="${sx(x)}" cy="${sz(z)}" r="${r}" class="${cls}"/>`;
    const text = (x, z, t, cls = "lbl") => `<text x="${sx(x)}" y="${sz(z)}" class="${cls}">${t}</text>`;
    const c = D.cng_best, z1 = D.z1, z2 = D.z2, z3 = D.z3, clr = D.clearance;

    function draw(key) {
      const v = D.variants[key];
      let s = `<line x1="0" y1="${sz(0)}" x2="${D.L + 300}" y2="${sz(0)}" class="axis"/>`;
      // габарит и плоскость клиренса
      s += rect(-D.lf, D.L - D.lf, clr, D.H, "ly-env");
      s += `<line x1="${sx(-D.lf)}" y1="${sz(clr)}" x2="${sx(D.L - D.lf)}" y2="${sz(clr)}" class="guide"/>`;
      // колёса
      for (const x of [0, D.wb]) s += circ(x, D.D / 2, D.D / 2, "ly-wheel") + circ(x, D.D / 2, 12, "ly-hub");
      // зоны
      s += rect(z1.x0, z1.x1, clr, clr + z1.h, "ly-zone") + rect(z2.x0, z2.x1, clr, clr + z2.h, "ly-zone");
      s += rect(z3.x0, z3.x1, z3.z_floor - z3.depth, z3.z_floor, "ly-zone");
      s += text(z1.x0 + 20, clr + z1.h + 30, "Z1") + text(z2.x0 + 20, clr + z2.h + 30, "Z2") + text(z3.x0 + 20, z3.z_floor + 30, "Z3");
      // пол багажника
      s += `<line x1="${sx(z3.x0 - 150)}" y1="${sz(z3.z_floor)}" x2="${sx(D.L - D.lf - 60)}" y2="${sz(z3.z_floor)}" class="ly-floor"/>`;
      // содержимое зон
      if (key === "bifuel") {
        s += rect(z1.x0 + 100, z1.x0 + 100 + 750, clr + 25, clr + z1.h - 5, "ly-fuel");
        s += text(z1.x0 + 130, clr + 40, "бензобак", "lbl ly-in");
        for (let i = 0; i < c.n2; i++) s += circ(z2.x0 + 20 + c.od2 / 2 + i * (c.od2 + 20), clr + 25 + c.od2 / 2, c.od2 / 2, "ly-cng");
        for (let i = 0; i < c.n3; i++) s += circ(z3.x0 + 20 + c.od3 / 2 + i * (c.od3 + 20), z3.z_floor - z3.depth + 20 + c.od3 / 2, c.od3 / 2, "ly-cng");
      } else {
        const b1 = z1.len * v.v1 / Math.max(z1.vol, 1), b2 = z2.len * v.v2 / Math.max(z2.vol, 1);
        s += rect(z1.x0, z1.x0 + b1, clr + 25, clr + z1.h, "ly-bat");
        if (v.v2 > 0) s += rect(z2.x1 - b2, z2.x1, clr + 25, clr + z2.h, "ly-bat");
        s += text(z1.x0 + 130, clr + 40, "батарея", "lbl ly-in");
        if (key === "erev") s += rect(z2.x0, z2.x0 + 200, clr + 25, clr + z2.h, "ly-fuel");
        // запаска лежит плашмя: сбоку видна как полоса шириной в диаметр колеса и высотой в ширину шины
        const zc = (z3.x0 + z3.x1) / 2;
        s += rect(zc - Math.min(D.D, z3.x1 - z3.x0) / 2, zc + Math.min(D.D, z3.x1 - z3.x0) / 2, z3.z_floor - z3.depth + 20, z3.z_floor - z3.depth + 205, "ly-spare");
      }
      // люди: точки H
      s += circ(D.x_front_h, D.zf, 28, "ly-h") + circ(D.x_rear_h, D.zr, 28, "ly-h");
      s += text(D.x_front_h - 60, D.zf + 70, "H") + text(D.x_rear_h - 60, D.zr + 70, "H");
      // центр масс: снаряжённый и полный
      s += `<path d="M ${sx(v.x_cg) - 30} ${sz(560)} l 30 -52 l 30 52 z" class="ly-cg"/>`;
      s += `<path d="M ${sx(v.x_cg_laden) - 30} ${sz(560)} l 30 -52 l 30 52 z" class="ly-cg2"/>`;
      // углы въезда и съезда — линии от колеса к кромкам бамперов
      const ain = D.angles.in * Math.PI / 180, aout = D.angles.out * Math.PI / 180;
      s += `<line x1="${sx(-D.lf)}" y1="${sz(D.lips.front)}" x2="${sx(-D.lf + (D.lips.front / Math.tan(ain)))}" y2="${sz(0)}" class="oc-ray"/>`;
      s += `<line x1="${sx(D.L - D.lf)}" y1="${sz(D.lips.rear)}" x2="${sx(D.L - D.lf - D.lips.rear / Math.tan(aout))}" y2="${sz(0)}" class="oc-ray"/>`;
      // размеры
      s += text(D.wb / 2 - 200, -90, `база ${D.wb}`) + text(-D.lf + 40, -90, `свес ${D.lf}`) + text(D.wb + 60, -90, `свес ${D.lr}`);
      $("ly-svg").innerHTML = s;

      $("ly-out").innerHTML =
        `<b>${v.text}</b>: снаряжённая ${fmt(v.curb)} кг, на передней оси ${fmt(v.front_curb * 100)} % · с людьми и багажом ${fmt(v.laden)} кг, ${fmt(v.front_laden * 100)} %<br>` +
        `Z1 — ${v.z1}; Z2 — ${v.z2}; Z3 — ${v.z3}<br>` +
        `Багажник ≈ ${fmt(v.trunk)} л${v.spare ? "" : " (без запаски — ремкомплект)"} · углы: въезд ${fmt(D.angles.in, 1)}°, съезд ${fmt(D.angles.out, 1)}°, рампа ${fmt(D.angles.ramp, 1)}° · разворот ${fmt(D.turn_d, 1)} м`;
    }
    $("ly-var").addEventListener("change", e => draw(e.target.value));
    draw($("ly-var").value);
  });
})();
