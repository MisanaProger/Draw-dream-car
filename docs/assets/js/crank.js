(function () {
  const app = document.getElementById("crank-app");
  if (!app) return;
  const NS = "http://www.w3.org/2000/svg";
  const $ = (id) => document.getElementById(id);
  const mech = $("crank-svg"), plot = $("crank-plot"), out = $("crank-readout");
  const r = 0.033; // радиус кривошипа, м
  const S = 2000;  // масштаб: пикселей на метр в схеме механизма
  let phi = 0, paused = false, last = null;

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    (parent || mech).appendChild(e);
    return e;
  }

  // Схема механизма
  const cyl = el("rect", { x: -45, y: -320, width: 90, height: 230, class: "cyl" });
  const crankCircle = el("circle", { cx: 0, cy: 0, r: r * S, class: "guide" });
  const rod = el("line", { class: "rod" });
  const crank = el("line", { x1: 0, y1: 0, class: "crank" });
  const piston = el("rect", { width: 80, height: 50, x: -40, class: "piston" });
  const pin = el("circle", { r: 6, class: "pin" });
  const main = el("circle", { cx: 0, cy: 0, r: 7, class: "pin" });
  const tdc = el("line", { x1: -60, x2: 60, class: "tdc" });

  const ru = (x, d) => x.toLocaleString("ru-RU", { minimumFractionDigits: d, maximumFractionDigits: d });
  function lambda() { return r / ($("rod").value / 1000); }
  function omega() { return $("rpm").value * 2 * Math.PI / 60; }
  function accel(p) { const l = lambda(); return r * omega() ** 2 * (Math.cos(p) + l * Math.cos(2 * p)); }
  function vel(p) { const l = lambda(); return r * omega() * (Math.sin(p) + l / 2 * Math.sin(2 * p)); }
  function disp(p) { const l = lambda(); return r * (1 - Math.cos(p)) + l * r / 4 * (1 - Math.cos(2 * p)); }

  // График ускорения по углу поворота
  function drawPlot() {
    plot.innerHTML = "";
    const W = 400, H = 260, x0 = 40, y0 = 130, sx = (W - 60) / (2 * Math.PI);
    const amax = r * omega() ** 2 * (1 + lambda());
    const sy = 100 / (r * (7000 * 2 * Math.PI / 60) ** 2 * 1.5);
    const axis = (x1, y1, x2, y2, c) => el("line", { x1, y1, x2, y2, class: c || "axis" }, plot);
    axis(x0, y0, W - 10, y0); axis(x0, 20, x0, H - 20);
    const t = (x, y, s, a) => { const e = el("text", { x, y, class: "lbl", "text-anchor": a || "start" }, plot); e.textContent = s; };
    t(x0 + 4, 30, "ускорение поршня, м/с²");
    t(W - 10, y0 + 16, "угол, °", "end");
    [0, 90, 180, 270, 360].forEach(d => { const x = x0 + d * Math.PI / 180 * sx; axis(x, y0 - 4, x, y0 + 4); t(x, y0 + 30, d, "middle"); });
    [-10000, 10000, 20000].forEach(a => { const y = y0 - a * sy; axis(x0 - 4, y, x0 + 4, y); t(x0 - 6, y + 4, a / 1000 + "k", "end"); });
    let d = "";
    for (let i = 0; i <= 360; i += 3) {
      const p = i * Math.PI / 180;
      d += (i ? "L" : "M") + (x0 + p * sx).toFixed(1) + "," + (y0 - accel(p) * sy).toFixed(1);
    }
    el("path", { d, class: "curve" }, plot);
    plot._map = { x0, y0, sx, sy };
    plot._marker = el("circle", { r: 5, class: "marker" }, plot);
    return amax;
  }

  function frame(ts) {
    if (last === null) last = ts;
    const dt = (ts - last) / 1000; last = ts;
    if (!paused) phi = (phi + omega() * dt / $("slow").value) % (2 * Math.PI);
    const L = $("rod").value / 1000;
    const px = r * Math.sin(phi), py = -r * Math.cos(phi);       // палец кривошипа
    const yPiston = py - Math.sqrt(L * L - px * px);              // палец поршня (вверх — минус)
    crank.setAttribute("x2", px * S); crank.setAttribute("y2", py * S);
    rod.setAttribute("x1", px * S); rod.setAttribute("y1", py * S);
    rod.setAttribute("x2", 0); rod.setAttribute("y2", yPiston * S);
    piston.setAttribute("y", yPiston * S - 30);
    pin.setAttribute("cx", px * S); pin.setAttribute("cy", py * S);
    const yTDC = (-r - L) * S - 30;
    tdc.setAttribute("y1", yTDC); tdc.setAttribute("y2", yTDC);
    cyl.setAttribute("y", yTDC - 10); cyl.setAttribute("height", 2 * r * S + 70);
    const m = plot._map;
    plot._marker.setAttribute("cx", m.x0 + phi * m.sx);
    plot._marker.setAttribute("cy", m.y0 - accel(phi) * m.sy);
    out.innerHTML =
      `угол ${(phi * 180 / Math.PI).toFixed(0)}° · ход от ВМТ ${ru(disp(phi) * 1000, 1)} мм · ` +
      `скорость ${ru(vel(phi), 1)} м/с · ускорение ${Math.round(accel(phi)).toLocaleString("ru-RU")} м/с² · ` +
      `λ = ${ru(lambda(), 3)} · в ВМТ ${Math.round(r * omega() ** 2 * (1 + lambda())).toLocaleString("ru-RU")} м/с²`;
    requestAnimationFrame(frame);
  }

  function update() {
    $("rpm-val").textContent = $("rpm").value;
    $("rod-val").textContent = $("rod").value;
    $("slow-val").textContent = "×" + $("slow").value;
    drawPlot();
  }
  ["rpm", "rod", "slow"].forEach(id => $(id).addEventListener("input", update));
  $("pause").addEventListener("click", () => { paused = !paused; $("pause").textContent = paused ? "Пуск" : "Пауза"; });
  update();
  requestAnimationFrame(frame);
})();
