(function () {
  const app = document.getElementById("cm-app");
  if (!app) return;
  const $ = (s) => app.querySelector(s);

  fetch(app.dataset.src).then(r => r.json()).then(data => {
    const steps = Object.keys(data);
    $("#cm-step").innerHTML = steps.map(k => `<option value="${k}">${data[k].title}</option>`).join("");
    const weights = {};
    steps.forEach(k => { weights[k] = data[k].criteria.map(c => c.weight); });

    function render() {
      const k = $("#cm-step").value, st = data[k], w = weights[k];
      const failed = st.fails.map(f => f.length > 0);
      $("#cm-fixed").textContent = "При условии: " + st.fixed + (st.method ? ". Метод: " + st.method : "");
      let html = `<table class="lab-table cm"><tr><th>Критерий</th><th>Вес</th>` +
        st.options.map((o, i) => `<th class="${failed[i] ? "cm-out" : ""}">${o.text}</th>`).join("") + `</tr>`;
      st.criteria.forEach((c, ci) => {
        html += `<tr><td title="${c.note.replace(/"/g, "&quot;")}">${c.text}</td>` +
          `<td><input type="range" min="0" max="5" step="1" value="${w[ci]}" data-ci="${ci}"><b>${w[ci]}</b></td>` +
          c.scores.map((s, i) => `<td class="cm-cell ${failed[i] ? "cm-out" : ""}">${s.toFixed(1).replace(".", ",")}</td>`).join("") + `</tr>`;
      });
      html += `<tr><td><b>${st.money ? "Баллы без денег" : "Итог"}</b>, из 100</td><td></td>` +
        st.options.map((_, i) => `<td class="cm-cell ${failed[i] ? "cm-out" : ""}"><b id="cm-t${i}"></b></td>`).join("") + `</tr>`;
      if (st.money) html += `<tr><td><b>${st.money.text}</b></td><td></td>` +
        st.money.values.map((v, i) => `<td class="cm-cell ${failed[i] ? "cm-out" : ""}"><b>${v} %</b></td>`).join("") + `</tr>`;
      html += `</table>`;
      $(".cm-matrix").innerHTML = html;
      app.querySelectorAll("input[data-ci]").forEach(inp => inp.addEventListener("input", () => {
        weights[k][+inp.dataset.ci] = +inp.value;
        inp.nextElementSibling.textContent = inp.value;
        update();
      }));
      update();

      function update() {
      const sw = w.reduce((a, b) => a + b, 0) || 1;
      const tot = st.options.map((_, i) => st.criteria.reduce((a, c, ci) => a + w[ci] * c.scores[i], 0) / (5 * sw) * 100);
      tot.forEach((t, i) => { document.getElementById("cm-t" + i).textContent = Math.round(t); });
      const ok = st.options.map((_, i) => !failed[i]);
      let best = -1;
      if (st.money) {
        st.money.values.forEach((v, i) => { if (ok[i] && (best < 0 || v < st.money.values[best])) best = i; });
      } else {
        tot.forEach((t, i) => { if (ok[i] && (best < 0 || t > tot[best])) best = i; });
      }
      const out = st.options.map((o, i) => failed[i] ? `«${o.text}» выбывает (${st.fails[i].join("; ")})` : null).filter(Boolean);
      $("#cm-result").innerHTML = (best >= 0 ? `Выбор: <b>${st.options[best].text}</b>` + (st.money ? " — по деньгам среди допущенных." : ".") : "") +
        (out.length ? "<br>" + out.join("<br>") : "");
      }
    }
    if (data.powertrain) $("#cm-step").value = "powertrain";
    $("#cm-step").addEventListener("change", render);
    render();
  });
})();
