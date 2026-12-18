// Глава 3.5. «Импульс удара»: замедление салона, смятие переднего свеса, OLC.
// Данные — docs/assets/data/crash.json (models/scripts/crash.py).
(function () {
  const app = document.getElementById("cr-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");
  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const sel = $("cr-var");
    const order = ["odb56_heavy", "odb56_light", "fw50_light", "fw56_light", "rcar15_heavy", "rail2.0", "rail1.5", "ref56", "ref64"];
    for (const k of order) if (D.pulses[k]) sel.insertAdjacentHTML("beforeend", `<option value="${k}">${D.pulses[k].label}</option>`);
    function draw() {
      const p = D.pulses[sel.value];
      const W = 900, H = 330, l = 60, r = 20, t = 16, b = 120;
      const tmax = 120, amax = Math.max(50, Math.ceil(Math.max(...p.a) / 10) * 10);
      const X = x => l + x / tmax * (W - l - r), Y = a => t + (1 - a / amax) * (H - t - b);
      let g = "";
      for (let a = 0; a <= amax; a += 10) g += `<line x1="${l}" x2="${W - r}" y1="${Y(a)}" y2="${Y(a)}" class="st-grid"/><text x="${l - 8}" y="${Y(a) + 5}" text-anchor="end" class="st-lbl">${a}</text>`;
      for (let x = 0; x <= tmax; x += 20) g += `<text x="${X(x)}" y="${Y(0) + 20}" text-anchor="middle" class="st-lbl">${x}</text>`;
      g += `<text x="${(l + W) / 2}" y="${Y(0) + 40}" text-anchor="middle" class="st-lbl">время, мс</text>`;
      g += `<text x="14" y="${Y(amax / 2)}" text-anchor="middle" class="st-lbl" transform="rotate(-90 14 ${Y(amax / 2)})">замедление, g</text>`;
      g += `<line x1="${l}" x2="${W - r}" y1="${Y(p.olc)}" y2="${Y(p.olc)}" class="ae-lim"/><text x="${W - r - 4}" y="${Y(p.olc) - 6}" text-anchor="end" class="st-lbl">OLC ${fmt(p.olc, 1)} g</text>`;
      g += `<polyline points="${p.t.map((x, i) => X(x) + "," + Y(p.a[i])).join(" ")}" class="cr-pulse"/>`;
      // полоса смятия: от бампера к щиту
      const yb = H - 60, L = Math.max(p.x_dash + 250, p.crush + 50), S = x => l + x / L * (W - l - r);
      g += `<rect x="${S(0)}" y="${yb}" width="${S(p.x_eng) - S(0)}" height="22" class="cr-zone"/>`;
      g += `<rect x="${S(p.x_eng)}" y="${yb}" width="${S(p.x_dash) - S(p.x_eng)}" height="22" class="cr-zone2"/>`;
      g += `<rect x="${S(p.x_dash)}" y="${yb}" width="${S(L) - S(p.x_dash)}" height="22" class="cr-cabin"/>`;
      g += `<rect x="${S(0)}" y="${yb + 6}" width="${S(p.crush) - S(0)}" height="10" class="cr-crush"/>`;
      g += `<text x="${S(p.x_eng)}" y="${yb - 6}" text-anchor="middle" class="st-lbl">мотор</text><text x="${S(p.x_dash)}" y="${yb - 6}" text-anchor="middle" class="st-lbl">щит</text>`;
      g += `<text x="${S(0)}" y="${yb + 40}" class="st-lbl">смятие от бампера: ${fmt(p.crush)} мм${p.barrier > 0 ? `, барьер смят на ${fmt(p.barrier)} мм` : ""}</text>`;
      $("cr-svg").setAttribute("viewBox", `0 0 ${W} ${H}`);
      $("cr-svg").innerHTML = g;
      const intr = p.intrusion > 0 ? `<b class="oc-bad">щит вдавлен на ${fmt(p.intrusion)} мм</b>` : "щит не вдавлен";
      $("cr-out").innerHTML = `До остановки ${fmt(p.dur)} мс · пик ${fmt(p.peak, 1)} g · среднее ${fmt(p.mean, 1)} g · OLC ${fmt(p.olc, 1)} g · ${intr}`;
    }
    sel.addEventListener("input", draw);
    draw();
  });
})();
