// Глава 3.6. «Каркас по материалам»: масса каркаса по вариантам и по группам, цвет — материал.
// Данные — docs/assets/data/materials.json (models/scripts/materials.py).
(function () {
  const app = document.getElementById("ma-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",").replace("-", "−");
  const MATS = { HSLA340: "HSLA 340", DP800: "DP800", PHS1500: "22MnB5 (горячая штамповка)", AL6082: "алюминий 6082", sheet: "листы 0,7 мм" };
  const CLS = { HSLA340: "ma-h", DP800: "ma-d", PHS1500: "ma-p", AL6082: "ma-a", sheet: "ma-s" };
  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const sel = $("ma-var");
    for (const v of D.variants) sel.insertAdjacentHTML("beforeend", `<option value="${v.key}">${v.name}</option>`);
    sel.value = D.pick;
    $("ma-legend").innerHTML = Object.keys(MATS).map(k => `<span><i class="ma-sw ${CLS[k]}"></i>${MATS[k]}</span>`).join("");
    function draw() {
      const v = D.variants.find(x => x.key === sel.value);
      const W = 900, l = 300, r = 70, rowH = 22, t = 30;
      const n = v.groups.length + 1;
      const H = t + n * rowH + 60;
      const kgMax = Math.max(...D.variants.flatMap(x => x.groups.map(g => g.kg)), v.sheet) * 1.05;
      const X = kg => l + kg / kgMax * (W - l - r);
      let g = "";
      for (let k = 0; k <= kgMax; k += 10) g += `<line x1="${X(k)}" x2="${X(k)}" y1="${t - 6}" y2="${t + n * rowH}" class="st-grid"/><text x="${X(k)}" y="${t + n * rowH + 18}" text-anchor="middle" class="st-lbl">${k}</text>`;
      g += `<text x="${(l + W - r) / 2}" y="${t + n * rowH + 40}" text-anchor="middle" class="st-lbl">масса группы с косынками и сваркой, кг</text>`;
      const rows = [...v.groups].sort((a, b) => b.kg - a.kg);
      rows.push({ name: "листы пола, щита, полки, брызговиков", mat: "sheet", kg: v.sheet, t: 0.7 });
      rows.forEach((gr, i) => {
        const y = t + i * rowH;
        g += `<text x="${l - 8}" y="${y + 15}" text-anchor="end" class="st-lbl">${gr.name}</text>`;
        g += `<rect x="${l}" y="${y + 3}" width="${X(gr.kg) - l}" height="${rowH - 6}" class="${CLS[gr.mat]}"/>`;
        g += `<text x="${X(gr.kg) + 6}" y="${y + 15}" class="st-lbl">${fmt(gr.t, 1)} мм</text>`;
      });
      $("ma-svg").setAttribute("viewBox", `0 0 ${W} ${H}`);
      $("ma-svg").innerHTML = g;
      // сводка по вариантам: полосы массы с порогом и целью R-STR-02
      const W2 = 1000, l2 = 400, r2 = 80, h2 = 24, t2 = 24;
      const H2 = t2 + D.variants.length * h2 + 30;
      const mMax = 260, X2 = m => l2 + m / mMax * (W2 - l2 - r2);
      let s = "";
      D.variants.forEach((x, i) => {
        const y = t2 + i * h2;
        const on = x.key === v.key ? " ma-on" : "";
        s += `<text x="${l2 - 8}" y="${y + 16}" text-anchor="end" class="st-lbl${on}">${x.name}</text>`;
        s += `<rect x="${l2}" y="${y + 4}" width="${X2(x.mass) - l2}" height="${h2 - 8}" class="ma-bar${on}"/>`;
        s += `<text x="${X2(x.mass) + 6}" y="${y + 16}" class="st-lbl">${fmt(x.mass)} кг</text>`;
      });
      for (const [m, lab] of [[170, "цель 170"], [215, "порог 215"]]) {
        s += `<line x1="${X2(m)}" x2="${X2(m)}" y1="${t2 - 6}" y2="${t2 + D.variants.length * h2}" class="ae-lim"/>`;
        s += `<text x="${X2(m)}" y="${t2 - 10}" text-anchor="middle" class="st-lbl">${lab}</text>`;
      }
      $("ma-sum").setAttribute("viewBox", `0 0 ${W2} ${H2}`);
      $("ma-sum").innerHTML = s;
      const eur = v.eur_per_kg == null ? "" : ` · к варианту «${D.variants.find(x => x.key === v.prev).name}»: ${fmt(v.mdm, 1)} кг за ${fmt(v.mdc)} € — <b class="${v.eur_per_kg > D.eur_limit ? "oc-bad" : ""}">${fmt(v.eur_per_kg, 1)} € за кг</b>`;
      $("ma-out").innerHTML = `Каркас ${fmt(v.mass)} кг · кручение ${fmt(v.k / 1000, 1)} кН·м/° · изгиб ${fmt(v.kb / 1000, 1)} кН/мм · детали ${fmt(v.cost)} € (${fmt(v.dc)} € к стали HSLA)${eur}`;
    }
    sel.addEventListener("input", draw);
    draw();
  });
})();
