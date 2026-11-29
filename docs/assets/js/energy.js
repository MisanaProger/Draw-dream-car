(function () {
  const app = document.getElementById("en-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const G = 9.81, RHO = 1.2;
  const fmt = (x, d = 1) => x.toFixed(d).replace(".", ",");

  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const E = D.energy;
    $("en-m").value = D.target_mass; $("en-cxa").value = D.cxa;
    $("en-f").value = E.f; $("en-ec").value = E.eta_city; $("en-eh").value = E.eta_hwy;

    function city(m, cxa, f, eta, pAcc, ac) {
      const ek = 0.5 * m * [15, 32, 50].reduce((a, v) => a + (v / 3.6) ** 2, 0);
      const er = m * G * f * 1000, ea = 0.5 * RHO * cxa * 7.5 ** 2 * 1000;
      const fuelJ = (ek + er + ea) / E.eta_trans / eta + pAcc * 195 / E.eta_alt / eta + ac * 195 / 0.33;
      const l = 100 * (fuelJ / (E.petrol_mj_per_l * 1e6) + E.idle_lph * 57 / 3600);
      return { l, parts: { "разгоны": ek, "качение": er, "воздух": ea } };
    }
    function hwy(m, cxa, f, eta, pAcc, ac) {
      const vs = 90 / 3.6, er = m * G * f * 1000, ea = 0.5 * RHO * cxa * vs * vs * 1000;
      const fuelJ = (er + ea) / E.eta_trans / eta + pAcc * (1000 / vs) / E.eta_alt / eta + ac * (1000 / vs) / 0.33;
      return { l: 100 * fuelJ / (E.petrol_mj_per_l * 1e6), parts: { "качение": er, "воздух": ea } };
    }
    const colors = { "разгоны": "var(--md-accent-fg-color)", "качение": "var(--md-primary-fg-color)", "воздух": "var(--md-default-fg-color--light)" };
    function bar(id, parts) {
      const t = Object.values(parts).reduce((a, b) => a + b, 0);
      $(id).innerHTML = Object.entries(parts).map(([k, v]) =>
        `<span style="width:${(v / t * 100).toFixed(1)}%;background:${colors[k]}" title="${k}">${v / t > 0.1 ? k + " " + Math.round(v / t * 100) + " %" : ""}</span>`).join("");
    }
    function update() {
      const m = +$("en-m").value + E.test_load_kg, cxa = +$("en-cxa").value, f = +$("en-f").value;
      const ec = +$("en-ec").value, eh = +$("en-eh").value, ac = $("en-ac").checked ? 1000 : 0;
      $("en-m-v").textContent = $("en-m").value; $("en-cxa-v").textContent = fmt(cxa, 2);
      $("en-f-v").textContent = fmt(f, 3); $("en-ec-v").textContent = Math.round(ec * 100) + " %";
      $("en-eh-v").textContent = Math.round(eh * 100) + " %";
      const c = city(m, cxa, f, ec, E.p_acc_w, ac), h = hwy(m, cxa, f, eh, E.p_acc_w, ac);
      const s = E.mixed_city_share, mx = s * c.l + (1 - s) * h.l, gas = mx * E.m3_per_l;
      const prof = D.profile.city * c.l + (1 - D.profile.city) * h.l;
      bar("en-bar-c", c.parts); bar("en-bar-h", h.parts);
      const state = gas <= D.eco_target ? "в цели" : gas <= D.eco_threshold ? "между целью и порогом" : "хуже порога";
      $("en-out").innerHTML =
        `Город: <b>${fmt(c.l)} л</b> · трасса 90 км/ч: <b>${fmt(h.l)} л</b> · смешанный цикл: <b>${fmt(mx, 2)} л = ${fmt(gas, 2)} м³</b> метана на 100 км — <b>${state}</b> (цель ${fmt(D.eco_target)}, порог ${fmt(D.eco_threshold)} м³). С поправкой на известное завышение модели (около 11 %) — ${fmt(gas / 1.115, 2)} м³.<br>` +
        `По профилю нашего клиента (${Math.round(D.profile.city * 100)} % город): ${fmt(prof * E.m3_per_l, 2)} м³/100 км, ` +
        `${fmt(prof * E.m3_per_l * 200 * D.gas_price / 1e6, 1)} млн сум метана в год при 20 000 км.`;
    }
    app.querySelectorAll("input").forEach(i => i.addEventListener("input", update));
    update();
  });
})();
