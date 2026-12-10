// Глава 3.2. «Сечение у стойки B» и «Сопряжение капота и стекла».
// Та же модель, что models/scripts/surfaces.py; данные — docs/assets/data/surfaces.json.
(function () {
  const $ = (id) => document.getElementById(id);
  const rad = (a) => a * Math.PI / 180, deg = (a) => a * 180 / Math.PI;
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");
  const app = $("sf-app"), app2 = $("sf-blend");
  if (!app && !app2) return;
  const src = (app || app2).dataset.src;

  fetch(src).then(r => r.json()).then(D => {
    const S = D.sec, T = D.trim, O = D.occ, Wh = D.W / 2;
    function section(th, taper) {
      const pts = [], tags = [], n = 12, zb = S.z_bottom, zs = S.z_shoulder;
      for (let i = 0; i <= n; i++) { const z = zb + (zs - zb) * i / n; pts.push([Wh - S.tuck_low * ((zs - z) / (zs - zb)) ** 2, z]); tags.push("door"); }
      for (let i = 1; i <= n; i++) { const z = zs + (D.belt - zs) * i / n; pts.push([Wh - S.tuck_up * ((z - zs) / (D.belt - zs)) ** 2, z]); tags.push("door"); }
      const t = Math.tan(rad(th)), yb = Wh - S.tuck_up - S.glass_inset - taper, zgt = D.H - S.roof_crown - S.rail_h;
      pts.push([yb, D.belt]); tags.push("glass");
      const ygt = yb - (zgt - D.belt) * t; pts.push([ygt, zgt]); tags.push("glass");
      const yre = ygt - S.rail_h * Math.tan(rad(Math.min(th + 30, 80))); pts.push([yre, D.H - S.roof_crown]); tags.push("rail");
      for (let i = 1; i <= n; i++) { const y = yre * (1 - i / n); pts.push([y, D.H - S.roof_crown * (y / yre) ** 2]); tags.push("roof"); }
      return { pts, tags, yre };
    }
    const halfArea = (pts) => {
      const poly = [[0, pts[0][1]], ...pts, [0, pts[pts.length - 1][1]]];
      let a = 0; for (let i = 0; i < poly.length; i++) { const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % poly.length]; a += x1 * y2 - x2 * y1; }
      return Math.abs(a) / 2;
    };
    const segDist = (px, pz, [x1, z1], [x2, z2]) => {
      const dx = x2 - x1, dz = z2 - z1, u = Math.max(0, Math.min(1, ((px - x1) * dx + (pz - z1) * dz) / (dx * dx + dz * dz)));
      return Math.hypot(px - x1 - u * dx, pz - z1 - u * dz);
    };
    const headClear = (s, y, z, r) => {
      let best = 1e9;
      for (let i = 0; i + 1 < s.pts.length; i++) {
        const a = s.pts[i], b = s.pts[i + 1];
        if (Math.max(a[1], b[1]) < D.belt) continue;
        best = Math.min(best, segDist(y, z, a, b) - T[s.tags[i + 1]] - r);
      }
      return best;
    };
    const yAt = (pts, z) => { for (let i = 0; i + 1 < pts.length; i++) { const [y1, z1] = pts[i], [y2, z2] = pts[i + 1]; if (z1 <= z && z <= z2 && z2 > z1) return y1 + (y2 - y1) * (z - z1) / (z2 - z1); } return pts[pts.length - 1][0]; };

    if (app) {
      const sx = (y) => 1100 + y, sz = (z) => 1650 - z;
      function update() {
        const th = +$("sf-th").value;
        $("sf-th-v").textContent = th;
        const s0 = section(th, 0), s = section(th, D.taper.front), sr = section(th, D.taper.rear);
        const A = 2 * halfArea(s0.pts) / 1e6 + D.tyres_m2 + D.mirrors_m2;
        const HF = D.heads.front, HR = D.heads.rear;
        const hf = headClear(s, O.y_front, HF.z, HF.r), hr = headClear(sr, O.y_rear, HR.z, HR.r);
        const zsh = D.zr + O.shoulder_above_h, ysh = yAt(sr.pts, zsh) - (zsh < D.belt ? T.door : T.glass) - (O.y_rear + O.shoulder_half);
        const path = (pts, sgn) => pts.map(([y, z]) => sx(sgn * y) + "," + sz(z)).join(" ");
        let g = `<line x1="0" y1="${sz(0)}" x2="2200" y2="${sz(0)}" class="axis"/>`;
        g += `<polygon points="${path(s0.pts, 1)} ${path([...s0.pts].reverse(), -1)}" class="sk-body"/>`;
        g += `<polyline points="${path(sr.pts.filter(p => p[1] >= D.belt), 1)}" class="guide"/>`;
        for (const sg of [-1, 1]) {
          g += `<rect x="${sx(sg * 748) - 92}" y="${sz(D.sec.z_bottom + 300)}" width="185" height="${D.sec.z_bottom + 300}" class="ly-wheel"/>`;
          g += `<circle cx="${sx(sg * O.y_front)}" cy="${sz(HF.z)}" r="${HF.r}" class="sk-head"/><circle cx="${sx(sg * O.y_front)}" cy="${sz(HF.z)}" r="${HF.r + O.head_side_clear}" class="sk-zone"/>`;
          g += `<line x1="${sx(sg * (O.y_rear - O.shoulder_half))}" y1="${sz(zsh)}" x2="${sx(sg * (O.y_rear + O.shoulder_half))}" y2="${sz(zsh)}" class="oc-ray"/>`;
        }
        g += `<text x="${sx(0)}" y="${sz(D.H) - 20}" text-anchor="middle" class="lbl" style="font-size:40px">крыша ${fmt(2 * s0.yre)} мм</text>`;
        $("sf-svg").innerHTML = g;
        const ok = (c, t) => c ? t : `<b class="oc-bad">${t}</b>`;
        $("sf-out").innerHTML =
          `Лобовая площадь ${fmt(A, 2)} м² · для CₓA ${fmt(D.cxa[0], 2)} м² нужен Cₓ ${fmt(D.cxa[0] / A, 3)} (порог ${fmt(D.cxa[1] / A, 3)})<br>` +
          ok(hf >= O.head_side_clear, `голова водителя — до края крыши ${fmt(hf)} мм`) + " · " +
          ok(hr >= O.head_side_clear, `голова заднего пассажира — ${fmt(hr)} мм`) + ` (нужно ${O.head_side_clear}) · ` +
          ok(ysh >= 0, `плечо сзади — до обивки ${fmt(ysh)} мм`);
      }
      app.querySelectorAll("input").forEach(i => i.addEventListener("input", update));
      update();
    }

    if (app2) {
      const B = D.blend;
      function kappa(type, u, s) {
        if (type === "G1") return B.dphi / s;
        if (type === "G2") return 2 * B.dphi / s * (1 - Math.abs(2 * u - 1));
        return 2 * B.dphi / s * Math.sin(Math.PI * u) ** 2;
      }
      function update() {
        const s = +$("sf-len").value, type = $("sf-type").value;
        $("sf-len-v").textContent = s;
        const lead = 300, n = 120, ds = s / n, pts = [], ks = [];
        let x = 0, z = 0, phi = B.phi_h;
        if (type === "G0") {
          // острая кромка: две прямые
          for (let i = 0; i <= 60; i++) { pts.push([x, z, B.phi_h]); ks.push(0); x += Math.cos(phi) * lead / 60; z += Math.sin(phi) * lead / 60; }
          phi = B.phi_h + B.dphi;
          for (let i = 0; i <= 60; i++) { pts.push([x, z, phi]); ks.push(0); x += Math.cos(phi) * lead / 60; z += Math.sin(phi) * lead / 60; }
        } else {
          for (let i = 0; i < 60; i++) { pts.push([x, z, phi]); ks.push(0); x += Math.cos(phi) * lead / 60; z += Math.sin(phi) * lead / 60; }
          for (let i = 0; i <= n; i++) { const k = kappa(type, i / n, s); pts.push([x, z, phi]); ks.push(k); phi += k * ds; x += Math.cos(phi) * ds; z += Math.sin(phi) * ds; }
          for (let i = 0; i < 60; i++) { pts.push([x, z, phi]); ks.push(0); x += Math.cos(phi) * lead / 60; z += Math.sin(phi) * lead / 60; }
        }
        const sx = (v) => 80 + v * 1.6, sz = (v) => 520 - v * 1.6, comb = 9000;
        let g = "";
        pts.forEach(([px, pz, ph], i) => {
          if (i % 2) return;
          const k = ks[i] * comb, nx = -Math.sin(ph), nz = Math.cos(ph);
          g += `<line x1="${sx(px)}" y1="${sz(pz)}" x2="${sx(px - nx * k)}" y2="${sz(pz - nz * k)}" class="sf-comb"/>`;
        });
        const tip = pts.filter((_, i) => i % 2 === 0).map(([px, pz, ph], j, arr) => { const i = j * 2, k = ks[i] * comb; return sx(px + Math.sin(ph) * k) + "," + sz(pz - Math.cos(ph) * k); });
        g += `<polyline points="${tip.join(" ")}" class="sf-comb-line"/>`;
        g += `<polyline points="${pts.map(([px, pz]) => sx(px) + "," + sz(pz)).join(" ")}" class="curve"/>`;
        g += `<text x="20" y="40" class="lbl" style="font-size:26px">капот → ветровое стекло; «гребёнка» — кривизна в каждой точке</text>`;
        $("sf-bsvg").innerHTML = g;
        const kmax = type === "G0" ? Infinity : (type === "G1" ? B.dphi / s : 2 * B.dphi / s);
        const txt = {
          G0: "острая кромка: касательная ломается, блик рвётся. Так делают только намеренную «линию характера».",
          G1: `дуга R ${fmt(1 / kmax)} мм: касательная непрерывна, но кривизна прыгает от 0 до 1/R — блик ломается на стыках.`,
          G2: `клотоиды: наименьший R ${fmt(1 / kmax)} мм, кривизна непрерывна — блик плавный. Минимум для класса A.`,
          G3: `синус²: наименьший R ${fmt(1 / kmax)} мм, непрерывна и скорость изменения кривизны — блик «течёт».`
        }[type];
        $("sf-bout").innerHTML = `Поворот касательной ${fmt(deg(B.dphi), 1)}° · ${txt}`;
      }
      app2.querySelectorAll("input, select").forEach(i => i.addEventListener("input", update));
      update();
    }
  });
})();
