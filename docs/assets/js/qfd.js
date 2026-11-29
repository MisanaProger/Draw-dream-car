(function () {
  const app = document.getElementById("qfd-app");
  if (!app) return;
  const SYM = { 9: "●", 3: "○", 1: "△" };

  fetch(app.dataset.src).then(r => r.json()).then(data => {
    const w = {};
    data.needs.forEach(n => (w[n.id] = n.weight));

    const head = `<tr><th>Что хочет клиент</th><th>Вес</th>` +
      data.metrics.map(m => `<th class="qfd-col"><span>${m.text}</span></th>`).join("") + `</tr>`;
    const rows = data.needs.map(n => {
      const rel = data.relations[n.id] || {};
      return `<tr><td>${n.text}</td>` +
        `<td><input type="range" min="0" max="5" step="1" value="${n.weight}" data-need="${n.id}"><b id="qfd-w-${n.id}">${n.weight}</b></td>` +
        data.metrics.map(m => `<td class="qfd-cell">${rel[m.id] ? SYM[rel[m.id]] : ""}</td>`).join("") + `</tr>`;
    }).join("");
    const foot = `<tr><td><b>Важность</b></td><td></td>` +
      data.metrics.map(m => `<td class="qfd-cell" id="qfd-s-${m.id}"></td>`).join("") + `</tr>`;
    app.querySelector(".qfd-matrix").innerHTML = `<table class="lab-table qfd">${head}${rows}${foot}</table>`;

    function update() {
      const score = {};
      let total = 0;
      data.metrics.forEach(m => (score[m.id] = 0));
      data.needs.forEach(n => {
        const rel = data.relations[n.id] || {};
        Object.entries(rel).forEach(([m, r]) => (score[m] += w[n.id] * r));
      });
      Object.values(score).forEach(s => (total += s));
      total = total || 1;
      const max = Math.max(...Object.values(score), 1);
      data.metrics.forEach(m => (document.getElementById("qfd-s-" + m.id).textContent = Math.round(score[m.id] / total * 100) + " %"));
      const sorted = [...data.metrics].sort((a, b) => score[b.id] - score[a.id]);
      app.querySelector(".qfd-bars").innerHTML = sorted.map(m =>
        `<div class="qfd-bar"><span class="qfd-name">${m.text} <small>${m.req}</small></span>` +
        `<span class="qfd-track"><span style="width:${(score[m.id] / max * 100).toFixed(1)}%"></span></span>` +
        `<span class="qfd-val">${Math.round(score[m.id] / total * 100)} %</span></div>`).join("");
    }

    app.querySelectorAll("input[data-need]").forEach(inp => inp.addEventListener("input", () => {
      w[inp.dataset.need] = +inp.value;
      document.getElementById("qfd-w-" + inp.dataset.need).textContent = inp.value;
      update();
    }));
    update();
  });
})();
