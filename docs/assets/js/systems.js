// Глава 2.4. «Матрица связей»: какие системы связаны и чем, по вариантам семейства.
// Данные — docs/assets/data/systems.json (models/scripts/systems.py).
(function () {
  const app = document.getElementById("sy-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const N = D.systems, short = (s) => s.replace("платформа и подвеска", "платформа").replace("силовая установка", "ДВС")
      .replace("тяговая батарея", "батарея").replace("газовая система", "газ").replace("электропривод", "электромотор");
    function draw() {
      const v = $("sy-var").value, typ = $("sy-type").value;
      const on = (s) => v === "all" || D.has[s].includes(v);
      const L = {};
      let shown = 0;
      for (const [a, b, t] of D.links) {
        if (!(on(a) && on(b))) continue;
        if (typ !== "all" && !t.includes(typ)) continue;
        L[a + "|" + b] = L[b + "|" + a] = t; shown++;
      }
      let h = "<table class='sy-dsm'><tr><th></th>" + N.map((s, i) => `<th class="${on(s) ? "" : "sy-off"}" title="${s}">${i + 1}</th>`).join("") + "<th>связей</th></tr>";
      N.forEach((a, i) => {
        const deg = N.filter(b => L[a + "|" + b]).length;
        h += `<tr class="${on(a) ? "" : "sy-off"}"><th>${i + 1}. ${short(a)}</th>` + N.map((b, j) =>
          i === j ? "<td class='sy-diag'></td>" : `<td class="${L[a + "|" + b] ? "sy-on" : ""}">${L[a + "|" + b] || ""}</td>`).join("") + `<td>${deg || ""}</td></tr>`;
      });
      $("sy-table").innerHTML = h + "</table>";
      $("sy-out").innerHTML = `Систем: <b>${N.filter(on).length}</b>, связей: <b>${shown}</b>. ` +
        Object.entries(D.types).map(([k, t]) => `${k} — ${t}`).join(", ");
    }
    app.querySelectorAll("select").forEach(s => s.addEventListener("change", draw));
    draw();
  });
})();
