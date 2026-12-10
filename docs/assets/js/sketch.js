// Глава 3.1. «Эскиз поверх компоновки»: силуэт из шести параметров и проверки твёрдых точек.
// Та же модель, что models/scripts/sketch.py; данные — docs/assets/data/sketch.json.
(function () {
  const app = document.getElementById("sk-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const rad = (a) => a * Math.PI / 180, deg = (a) => a * 180 / Math.PI;
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");

  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const LM = D.limits, V = D.vision, HF = D.heads.front, HR = D.heads.rear, E = D.eye, eb = LM.engine_box;
    function build(p) {
      const a = rad(p.ws), b = rad(p.bl), zEdge = D.H - D.profile.roof_drop;
      const need = HF.r + LM.head_clear;
      const xAtHead = HF.x - need / Math.sin(a);
      const xHeader = xAtHead + (zEdge - HF.z) / Math.tan(a);
      const hf = [-D.lf + 50, p.hood], hr = [eb.x1, eb.top_z + LM.pedestrian_gap];
      const k = (hr[1] - hf[1]) / (hr[0] - hf[0]), ta = Math.tan(a);
      const xCowl = (zEdge - xHeader * ta - hf[1] + k * hf[0]) / (k - ta);
      const zCowl = hf[1] + k * (xCowl - hf[0]);
      const xAtR = HR.x + need / Math.sin(b);
      const xRoofEnd = xAtR - (zEdge - HR.z) / Math.tan(b);
      const xDeck = xRoofEnd + (zEdge - p.deck) / Math.tan(b);
      const deckLen = D.tail - 40 - xDeck;
      const pts = [[-D.lf, 220], [-D.lf, D.profile.bumper_z], hf, [xCowl, zCowl], [xHeader, zEdge],
        [(xHeader + xRoofEnd) / 2, D.H], [xRoofEnd, zEdge], [xDeck, p.deck], [D.tail - 40, p.deck + 10], [D.tail, p.deck - 80], [D.tail, 300]];
      const eff = deg(Math.atan((zEdge - (p.deck + 10)) / (D.tail - 40 - xRoofEnd)));
      const gapF = hf[1] + k * (eb.x0 - hf[0]) - eb.top_front_z;
      const z5 = E.v2 - (E.x - xCowl) * Math.tan(rad(V.datum_down_deg));
      const trunk = (D.tail - 60 - D.x_seat) * LM.trunk_width * (p.deck - 50 - LM.trunk_floor_z) / 1e6 * LM.trunk_fill;
      const glass = Math.hypot(xHeader - xCowl, zEdge - zCowl) * LM.glass_width / 1e6;
      return { pts, xCowl, zCowl, xHeader, xRoofEnd, xDeck, deckLen, eff, gapF, z5, trunk, glass, zEdge };
    }
    const X0 = D.lf + 120, HH = 1650, sx = (x) => X0 + x, sz = (z) => HH - z;
    function update() {
      const p = { ws: +$("sk-ws").value, bl: +$("sk-bl").value, deck: +$("sk-deck").value, hood: +$("sk-hood").value };
      $("sk-ws-v").textContent = p.ws; $("sk-bl-v").textContent = p.bl; $("sk-deck-v").textContent = p.deck; $("sk-hood-v").textContent = p.hood;
      const g = build(p);
      let s = `<line x1="0" y1="${sz(0)}" x2="${D.L + 400}" y2="${sz(0)}" class="axis"/>`;
      s += `<polygon points="${g.pts.map(([x, z]) => sx(x) + "," + sz(z)).join(" ")} ${sx(D.wb + 311)},${sz(300)} ${sx(-D.lf)},${sz(220)}" class="sk-body"/>`;
      s += `<rect x="${sx(eb.x0)}" y="${sz(eb.top_z)}" width="${eb.x1 - eb.x0}" height="${eb.top_z - 300}" class="sk-engine"/>`;
      for (const x of [0, D.wb]) s += `<circle cx="${sx(x)}" cy="${sz(D.D / 2)}" r="${D.D / 2}" class="ly-wheel"/>`;
      for (const h of [HF, HR]) s += `<circle cx="${sx(h.x)}" cy="${sz(h.z)}" r="${h.r}" class="sk-head"/><circle cx="${sx(h.x)}" cy="${sz(h.z)}" r="${h.r + LM.head_clear}" class="sk-zone"/>`;
      s += `<circle cx="${sx(D.x_front_h)}" cy="${sz(D.zf)}" r="26" class="ly-h"/><circle cx="${sx(D.x_rear_h)}" cy="${sz(D.zr)}" r="26" class="ly-h"/>`;
      const L5 = 2200;
      s += `<line x1="${sx(E.x)}" y1="${sz(E.v2)}" x2="${sx(E.x - L5)}" y2="${sz(E.v2 - L5 * Math.tan(rad(5)))}" class="oc-ray"/>`;
      s += `<line x1="${sx(-D.lf)}" y1="${sz(D.H)}" x2="${sx(D.tail)}" y2="${sz(D.H)}" class="guide"/>`;
      $("sk-svg").innerHTML = s;
      const ok = (c, t) => c ? t : `<b class="oc-bad">${t}</b>`;
      $("sk-out").innerHTML =
        `Стык капота и стекла в ${fmt(g.xCowl)} мм от передней оси · ветровое стекло ≈ ${fmt(g.glass, 2)} м² · ` +
        ok(g.gapF >= LM.pedestrian_gap - 0.5, `капот над мотором спереди ${fmt(g.gapF)} мм`) + "<br>" +
        ok(g.deckLen >= LM.deck_min, `крышка багажника ${fmt(g.deckLen)} мм${g.deckLen < LM.deck_min ? " — это уже фастбэк" : ""}`) + " · " +
        ok(!(g.eff >= LM.ahmed[0] && g.eff <= LM.ahmed[1]), `наклон кормы ${fmt(g.eff, 1)}°${g.eff >= LM.ahmed[0] && g.eff <= LM.ahmed[1] ? " — зона кризиса обтекания" : ""}`) +
        ` · багажник ≈ ${fmt(g.trunk)} л · ` + ok(g.zCowl <= g.z5, `обзор 5° вниз`);
    }
    app.querySelectorAll("input").forEach(i => i.addEventListener("input", update));
    update();
  });
})();
