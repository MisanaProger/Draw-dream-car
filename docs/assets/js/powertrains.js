(function () {
  const app = document.getElementById("pt-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");

  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const C = D.consts, V = D.variants;
    $("pt-petrol").value = C.prices.petrol_l; $("pt-cng").value = C.prices.cng_m3;
    $("pt-kwh").value = Math.round(C.home_share * C.prices.kwh_home + (1 - C.home_share) * C.prices.kwh_station);
    $("pt-bat").value = 100;

    function update() {
      const pp = +$("pt-petrol").value, pc = +$("pt-cng").value, pe = +$("pt-kwh").value, bm = +$("pt-bat").value / 100;
      $("pt-petrol-v").textContent = fmt(pp / 1000, 1); $("pt-cng-v").textContent = fmt(pc / 1000, 2);
      $("pt-kwh-v").textContent = fmt(pe); $("pt-bat-v").textContent = fmt(bm * 100);
      const rows = Object.entries(V).map(([k, v]) => {
        const usd = v.other_usd + v.kwh * v.bat_usd_kwh * bm;
        const prem = usd * C.usd_rub * C.price_chain / 1e6 / C.base_price_rub_mln * 100;
        const c100 = v.q.petrol_l * pp + v.q.cng_m3 * pc + v.q.kwh * pe;
        const e5 = c100 * C.km_5y / 100 / 1e6 / C.base_price_uzs_mln * 100;
        return { k, v, prem, e5, tco: prem + e5, c100 };
      });
      const max = Math.max(...rows.map(r => r.tco), 1);
      const best = rows.reduce((a, b) => (b.tco < a.tco ? b : a));
      $("pt-bars").innerHTML = rows.map(r => {
        const fits = r.v.bat_l <= C.bay_litres + 0.5;
        const ev = r.v.ev_km ? `${fmt(r.v.ev_km)} / ${fmt(r.v.ev_km_w)} км` : "—";
        return `<div class="pt-row${r.k === best.k ? " pt-best" : ""}">
          <span class="pt-name">${r.v.text}<small>${fmt(r.v.mass)} кг${r.v.bat_l ? " · отсек " + fmt(r.v.bat_l) + " л" + (fits ? "" : " — не влезает") : ""} · электро ${ev}</small></span>
          <span class="pt-track"><span class="pt-prem" style="width:${(Math.max(r.prem, 0) / max * 100).toFixed(1)}%"></span><span class="pt-en" style="width:${(r.e5 / max * 100).toFixed(1)}%"></span></span>
          <span class="pt-val">${fmt(r.tco)} %</span></div>`;
      }).join("");
      $("pt-best").innerHTML = `Дешевле всех во владении: <b>${best.v.text}</b> — ${fmt(best.tco)} % цены машины за 5 лет (${fmt(best.prem)} % доплата + ${fmt(best.e5)} % энергия).`;
    }
    app.querySelectorAll("input").forEach(i => i.addEventListener("input", update));
    update();
  });
})();
