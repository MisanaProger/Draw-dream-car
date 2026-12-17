// Глава 3.3. «Бюджет сопротивления» и «Воздух против качения».
// Данные — docs/assets/data/aero.json (models/scripts/aero.py по расчётам OpenFOAM).
(function () {
  const app = document.getElementById("ae-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");
  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const Lm = D.limits, F = D.fuel, sel = $("ae-var");
    for (const [k, b] of Object.entries(D.budgets)) sel.insertAdjacentHTML("beforeend", `<option value="${k}"${k === "decision" ? " selected" : ""}>${b.label}</option>`);
    function update() {
      const kOn = $("ae-k").checked, v = +$("ae-v").value, B = D.budgets[sel.value];
      B.target = Lm.target; B.threshold = Lm.threshold; B.k = Lm.k;
      $("ae-v-v").textContent = v;
      const rows = B.rows.map((r, i) => ({ name: r.name, cxa: i === 0 && !kOn ? r.cxa / B.k : r.cxa }));
      const cxa = rows.reduce((s, r) => s + r.cxa, 0);
      const W = 900, x0 = 330, scale = (W - x0 - 60) / 1.0, rh = 30;
      let g = "";
      let acc = 0;
      rows.forEach((r, i) => {
        const y = 10 + i * (rh + 6);
        g += `<text x="${x0 - 8}" y="${y + rh * 0.7}" text-anchor="end" class="lbl" style="font-size:14px">${r.name.length > 42 ? r.name.slice(0, 41) + "…" : r.name}</text>`;
        g += `<rect x="${x0 + acc * scale}" y="${y}" width="${Math.max(r.cxa * scale, 1)}" height="${rh}" class="${i === 0 ? "ae-main" : "ae-add"}"/>`;
        g += `<text x="${x0 + (acc + r.cxa) * scale + 6}" y="${y + rh * 0.7}" class="lbl" style="font-size:13px">${fmt(r.cxa, 3)}</text>`;
        acc += r.cxa;
      });
      const yb = 10 + rows.length * (rh + 6) + 6;
      for (const [val, nm, anc, dx] of [[B.target, "цель", "end", -4], [B.threshold, "порог", "start", 4]]) {
        const x = x0 + val * scale;
        g += `<line x1="${x}" y1="0" x2="${x}" y2="${yb + 10}" class="ae-lim"/><text x="${x + dx}" y="${yb + 26}" text-anchor="${anc}" class="lbl" style="font-size:13px">${nm} ${fmt(val, 2)}</text>`;
      }
      $("ae-svg").setAttribute("viewBox", `0 0 ${W} ${yb + 34}`);
      $("ae-svg").innerHTML = g;
      const vs = v / 3.6, pa = 0.5 * F.rho * cxa * vs ** 3 / 1000, pr = F.m * F.g * F.f * vs / 1000;
      const ok = cxa <= B.target ? "в цели" : (cxa <= B.threshold ? "в пороге" : "<b class=\"oc-bad\">выше порога</b>");
      $("ae-out").innerHTML = `CₓA ≈ ${fmt(cxa, 3)} м² — ${ok} R-AERO-01 · Cₓ ≈ ${fmt(cxa / B.A_tot, 3)}<br>` +
        `На ${v} км/ч: воздух ${fmt(pa, 1)} кВт, качение ${fmt(pr, 1)} кВт — на воздух уходит ${fmt(100 * pa / (pa + pr))} % мощности на колёсах`;
    }
    app.querySelectorAll("input, select").forEach(i => i.addEventListener("input", update));
    update();
  });
})();
