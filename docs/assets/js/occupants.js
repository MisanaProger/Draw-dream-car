// Глава 2.1. «Человек в разрезе»: посадка двух рядов, крыша и CₓA при подъёме пола.
// Модель та же, что в models/scripts/occupant_package.py; данные — docs/assets/data/occupants.json.
(function () {
  const app = document.getElementById("oc-app");
  if (!app) return;
  const $ = (id) => document.getElementById(id);
  const fmt = (x, d = 0) => x.toFixed(d).replace(".", ",");
  const rad = (a) => a * Math.PI / 180;

  fetch(app.dataset.src).then(r => r.json()).then(D => {
    const S = D.seg, P = D.posture, C = D.cal, V = D.vision;
    const f5 = D.people.f5.h, m95 = D.people.m95.h;
    const head = (h, t) => S.hpoint_to_head * h * Math.cos(rad(t));
    const knee = (h) => P.knee_small_deg + Math.min(Math.max((h - f5) / (m95 - f5), 0), 1.2) * (P.knee_large_deg - P.knee_small_deg);
    function reach(h, h30, k) {
      const t = S.thigh * h, l = S.lower_leg * h, a = S.ankle * h;
      const d = Math.sqrt(t * t + l * l - 2 * t * l * Math.cos(rad(k)));
      const dz = h30 - a;
      return Math.sqrt(Math.max(d * d - dz * dz, 0));
    }
    // Расстояние между рядами — по цели R-ERG-03 от водителя 185 см
    const COUPLE = 800;
    const rearX = reach(1850, P.h30_front, knee(1850)) + COUPLE;

    function design(raise, absorb) {
      const h30f = absorb ? Math.max(P.h30_front - raise, P.h30_front_min) : P.h30_front;
      const h30r = absorb ? Math.max(P.h30_rear - raise, P.h30_rear_min) : P.h30_rear;
      const heel = D.clearance + C.floor + raise;
      const heelR = heel + P.h30_front + P.rear_rise - P.h30_rear;
      const zf = heel + h30f, zr = heelR + h30r;
      const lining = Math.max(zf + head(m95, P.torso_front_deg) + C.gap_f, zr + head(m95, P.torso_rear_deg) + C.gap_r + C.drop);
      const roof = lining + D.roof_stack;
      return { h30f, h30r, heel, heelR, zf, zr, lining, roof, cxa: D.aero_ref.cxa * roof / D.aero_ref.height };
    }

    const W = 2900, H = 1700, X0 = 620;          // мм; пятка водителя в x = X0, перед машины слева
    const sx = (x) => X0 + x, sz = (z) => H - z;
    const line = (a, b, cls) => `<line x1="${sx(a[0])}" y1="${sz(a[1])}" x2="${sx(b[0])}" y2="${sz(b[1])}" class="${cls}"/>`;

    function person(hx, hz, h, torso, footX, footZ, cls) {
      // туловище до плеч, шея и голова; глаза — в точке V относительно точки H (Правила ООН № 125)
      const r = 0.065 * h;
      const sh = [hx + 0.30 * h * Math.sin(rad(torso)), hz + 0.30 * h * Math.cos(rad(torso))];
      const hc = [hx + V.v1.x + 0.8 * r, hz + head(h, torso) - r];
      // колено: пересечение окружностей бедра (от H) и голени (от лодыжки)
      const t = S.thigh * h, l = S.lower_leg * h;
      const ank = [footX, footZ + S.ankle * h];
      const dx = ank[0] - hx, dz = ank[1] - hz, d = Math.hypot(dx, dz);
      const a = (t * t - l * l + d * d) / (2 * d), hh = Math.sqrt(Math.max(t * t - a * a, 0));
      const mx = hx + a * dx / d, mz = hz + a * dz / d;
      const kn = [mx + hh * dz / d, mz - hh * dx / d];
      const k2 = [mx - hh * dz / d, mz + hh * dx / d];
      const kk = kn[1] > k2[1] ? kn : k2;            // колено вверх
      return line([hx, hz], sh, cls) + line(sh, [hc[0] + 0.3 * r, hc[1] - 0.8 * r], cls) +
        `<circle cx="${sx(hc[0])}" cy="${sz(hc[1])}" r="${r}" class="${cls} oc-head"/>` +
        line([hx, hz], kk, cls) + line(kk, ank, cls) + line(ank, [footX - 0.13 * h, footZ], cls) +
        `<circle cx="${sx(hx)}" cy="${sz(hz)}" r="22" class="oc-h"/>`;
    }

    function update() {
      const hd = +$("oc-driver").value * 10, hr = +$("oc-rear").value * 10;
      const raise = +$("oc-raise").value, absorb = $("oc-absorb").checked;
      $("oc-driver-v").textContent = fmt(hd / 10); $("oc-rear-v").textContent = fmt(hr / 10); $("oc-raise-v").textContent = fmt(raise);
      const g = design(raise, absorb);
      const fx = reach(hd, g.h30f, knee(hd));
      const gapF = g.lining - (g.zf + head(hd, P.torso_front_deg));
      const gapR = g.lining - C.drop - (g.zr + head(hr, P.torso_rear_deg));
      const kneeR = S.thigh * hr * Math.cos(rad(P.rear_thigh_deg)) + P.knee_radius;
      const kneeGap = rearX - fx - P.seatback_offset - kneeR;

      let s = `<line x1="0" y1="${sz(0)}" x2="${W}" y2="${sz(0)}" class="axis"/>`;
      s += `<rect x="${sx(-150)}" y="${sz(D.clearance + C.floor + raise)}" width="${rearX + 450}" height="${raise}" class="oc-bay"/>`;
      s += line([-300, D.clearance + C.floor + raise], [rearX + 400, D.clearance + C.floor + raise], "oc-floor");
      // крыша
      s += `<rect x="${sx(fx - 750)}" y="${sz(g.roof)}" width="${rearX - fx + 1150}" height="${D.roof_stack}" class="oc-roof"/>`;
      s += `<line x1="${sx(fx - 750)}" y1="${sz(D.aero_ref.height)}" x2="${sx(rearX + 400)}" y2="${sz(D.aero_ref.height)}" class="guide"/>`;
      s += `<text x="${sx(fx + 700)}" y="${sz(D.aero_ref.height) - 18}" class="lbl">1500 мм — высота при CₓA 0,70</text>`;
      // сиденья: подушка и спинка
      const seat = (x, z, t) => line([x - 380, z - 20], [x + 60, z - 70], "oc-seat") +
        line([x + 60, z - 70], [x + 60 + 680 * Math.sin(rad(t)), z - 70 + 680 * Math.cos(rad(t))], "oc-seat");
      s += seat(fx, g.zf, P.torso_front_deg) + seat(rearX, g.zr, P.torso_rear_deg);
      // люди
      s += person(fx, g.zf, hd, P.torso_front_deg, 0, g.heel, "oc-p1");
      const rfx = rearX - kneeR - 0.12 * hr;
      s += person(rearX, g.zr, hr, P.torso_rear_deg, rfx, g.heelR, "oc-p2");
      // глаза и луч 5° вниз
      const eye = [fx + V.v2.x, g.zf + V.v2.z];
      s += `<line x1="${sx(eye[0])}" y1="${sz(eye[1])}" x2="${sx(eye[0] - 1400)}" y2="${sz(eye[1] - 1400 * Math.tan(rad(V.datum_down_deg)))}" class="oc-ray"/>`;
      s += `<line x1="${sx(eye[0])}" y1="${sz(eye[1] + 76)}" x2="${sx(eye[0] - 1400)}" y2="${sz(eye[1] + 76 + 1400 * Math.tan(rad(V.datum_up_deg)))}" class="oc-ray"/>`;
      s += `<text x="${sx(eye[0] - 1400)}" y="${sz(eye[1] - 1400 * Math.tan(rad(V.datum_down_deg))) + 55}" class="lbl">5° вниз</text><text x="${sx(eye[0] - 1400)}" y="${sz(eye[1] + 76 + 1400 * Math.tan(rad(V.datum_up_deg))) - 20}" class="lbl">7° вверх</text>`;
      s += `<text x="${sx(-140)}" y="${sz(D.clearance + C.floor) + 60}" class="lbl">${raise ? "отсек: пол +" + raise + " мм" : "обычный пол"}</text>`;
      $("oc-svg").innerHTML = s;

      const cx3 = Math.round(g.cxa * 1000) / 1000;
      const st = cx3 <= D.aero.target + 1e-9 ? "в цели" : (cx3 <= D.aero.threshold ? "между целью и порогом" : "хуже порога");
      const ok = (x, lim) => x >= lim ? fmt(x) + " мм" : `<b class="oc-bad">${fmt(x)} мм</b>`;
      $("oc-out").innerHTML =
        `Крыша <b>${fmt(g.roof)} мм</b> · CₓA <b>${fmt(g.cxa, 3)}</b> м² — ${st} R-AERO-01 · H30 ${fmt(g.h30f)} / ${fmt(g.h30r)} мм<br>` +
        `Над головой: водитель ${ok(gapF, 0)}, сзади ${ok(gapR, 0)} · колени заднего пассажира до спинки ${ok(kneeGap, 0)}`;
    }
    app.querySelectorAll("input").forEach(i => i.addEventListener("input", update));
    update();
  });
})();
