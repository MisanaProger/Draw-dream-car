(function () {
  const app = document.getElementById("mp-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const modes = [
    { key: "city", name: "город", color: "var(--md-accent-fg-color)" },
    { key: "hwy", name: "трасса", color: "var(--md-primary-fg-color)" },
    { key: "mtn", name: "горы и плохие дороги", color: "var(--md-default-fg-color--light)" }
  ];
  const fmt = (x) => Math.round(x).toLocaleString("ru-RU");

  function bar(id, parts) {
    const total = parts.reduce((a, p) => a + p.v, 0) || 1;
    $(id).innerHTML = parts.map(p =>
      `<span style="width:${(p.v / total * 100).toFixed(1)}%;background:${p.c}" title="${p.n}: ${Math.round(p.v / total * 100)} %">${p.v / total > 0.08 ? Math.round(p.v / total * 100) + " %" : ""}</span>`).join("");
  }

  function update() {
    let city = +$("mp-city").value, hwy = +$("mp-hwy").value;
    if (city + hwy > 100) { hwy = 100 - city; $("mp-hwy").value = hwy; }
    const mtn = 100 - city - hwy;
    $("mp-city-v").textContent = city + " %";
    $("mp-hwy-v").textContent = hwy + " %";
    $("mp-mtn-v").textContent = mtn + " %";
    const km = +$("mp-km").value, years = +$("mp-years").value;
    $("mp-km-v").textContent = fmt(km);
    $("mp-years-v").textContent = years;
    const share = { city: city / 100, hwy: hwy / 100, mtn: mtn / 100 };
    const speed = { city: +$("mp-v-city").value, hwy: +$("mp-v-hwy").value, mtn: +$("mp-v-mtn").value };
    const hours = {}; let H = 0;
    modes.forEach(m => { hours[m.key] = km * share[m.key] / speed[m.key]; H += hours[m.key]; });
    bar("mp-bar-km", modes.map(m => ({ v: share[m.key], c: m.color, n: m.name })));
    bar("mp-bar-h", modes.map(m => ({ v: hours[m.key], c: m.color, n: m.name })));
    $("mp-table").innerHTML = modes.map(m =>
      `<tr><td>${m.name}</td><td>${fmt(km * share[m.key])}</td><td>${fmt(hours[m.key])}</td><td>${Math.round(hours[m.key] / H * 100)} %</td></tr>`).join("") +
      `<tr><td><b>итого за год</b></td><td><b>${fmt(km)}</b></td><td><b>${fmt(H)}</b></td><td>средняя ${(km / H).toFixed(1).replace(".", ",")} км/ч</td></tr>`;
    $("mp-life").innerHTML = `За ${years} лет: <b>${fmt(km * years)} км</b> и <b>${fmt(H * years)} моточасов</b>, из них в городе — ${fmt(hours.city * years)} ч.`;
  }
  ["mp-km", "mp-years", "mp-city", "mp-hwy", "mp-v-city", "mp-v-hwy", "mp-v-mtn"].forEach(id => $(id).addEventListener("input", update));
  update();
})();
