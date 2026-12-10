// Глава 2.3. «Стоимость кузова от выпуска»: переменная часть + оснастка / выпуск для пяти технологий.
// Числа — models/project/platform.yaml, расчёт тот же, что в models/scripts/platform.py.
(function () {
  const app = document.getElementById("pf-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  const COLORS = { stamped: "#5b8def", soft: "#9b7ede", tube: "#e8833a", alu: "#4fb37a", donor: "#c9b458" };

  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const O = D.options, keys = Object.keys(O);
    const W = 640, H = 340, ml = 56, mr = 12, mt = 12, mb = 40;
    const v0 = 1000, v1 = 700000, c0 = 0, c1 = 1200;
    const sx = (v) => ml + (Math.log10(v) - Math.log10(v0)) / (Math.log10(v1) - Math.log10(v0)) * (W - ml - mr);
    const sy = (c) => mt + (1 - (Math.min(c, c1) - c0) / (c1 - c0)) * (H - mt - mb);
    const cost = (o, v, y) => o.var + o.invest * 1e6 / (v * y);

    function update() {
      const vol = Math.round(Math.pow(10, +$("pf-vol").value));
      const years = +$("pf-years").value;
      $("pf-vol-v").textContent = fmt(vol); $("pf-years-v").textContent = years;
      let s = `<line x1="${ml}" y1="${H - mb}" x2="${W - mr}" y2="${H - mb}" class="axis"/><line x1="${ml}" y1="${mt}" x2="${ml}" y2="${H - mb}" class="axis"/>`;
      for (const v of [1000, 3000, 10000, 30000, 100000, 300000]) {
        s += `<line x1="${sx(v)}" y1="${mt}" x2="${sx(v)}" y2="${H - mb}" class="guide"/><text x="${sx(v) - 10}" y="${H - mb + 16}" class="lbl">${v >= 1000 ? v / 1000 + "k" : v}</text>`;
      }
      for (const c of [0, 300, 600, 900, 1200]) s += `<text x="4" y="${sy(c) + 4}" class="lbl">${c}</text>`;
      s += `<text x="${ml + 6}" y="${mt + 12}" class="lbl">тыс. ₽ на кузов</text><text x="${W - 150}" y="${H - 4}" class="lbl">машин в год</text>`;
      s += `<line x1="${sx(D.vaz)}" y1="${mt}" x2="${sx(D.vaz)}" y2="${H - mb}" class="tdc"/><text x="${sx(D.vaz) - 34}" y="${mt + 26}" class="lbl">ВАЗ</text>`;
      for (const k of keys) {
        let d = "";
        for (let i = 0; i <= 80; i++) {
          const v = Math.pow(10, Math.log10(v0) + i / 80 * (Math.log10(v1) - Math.log10(v0)));
          d += (i ? "L" : "M") + sx(v).toFixed(1) + " " + sy(cost(O[k], v, years)).toFixed(1);
        }
        s += `<path d="${d}" fill="none" stroke="${COLORS[k]}" stroke-width="2.5"/>`;
      }
      s += `<line x1="${sx(vol)}" y1="${mt}" x2="${sx(vol)}" y2="${H - mb}" stroke="currentColor" stroke-width="1.5"/>`;
      $("pf-svg").innerHTML = s;
      const rank = keys.map(k => [k, cost(O[k], vol, years)]).sort((a, b) => a[1] - b[1]);
      $("pf-out").innerHTML = rank.map(([k, c], i) =>
        `<span style="color:${COLORS[k]}">■</span> ${i === 0 ? "<b>" : ""}${O[k].text}: ${fmt(c)} тыс. ₽${i === 0 ? "</b>" : ""}` +
        ` · оснастка ${fmt(O[k].invest, 1)} млрд${O[k].invest > D.limit ? " (больше бюджета " + fmt(D.limit, 2) + ")" : ""} · ${O[k].mass} кг`).join("<br>");
    }
    app.querySelectorAll("input").forEach(i => i.addEventListener("input", update));
    update();
  });
})();
