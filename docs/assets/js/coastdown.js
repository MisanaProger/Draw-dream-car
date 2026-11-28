(function () {
  const app = document.getElementById("cd-app");
  if (!app) return;
  const NS = "http://www.w3.org/2000/svg";
  const $ = (id) => document.getElementById(id);
  const g = 9.81;
  const intervals = [[100, 80], [80, 60], [60, 40], [40, 20], [30, 10], [100, 20]];

  function params() {
    const m = +$("cd-m").value, cxa = +$("cd-cxa").value, f = +$("cd-f").value;
    const rho = +$("cd-rho").value, delta = +$("cd-delta").value;
    return { me: m * (1 + delta), F0: m * g * f, k: 0.5 * rho * cxa };
  }
  // Точное решение для времени выбега от v1 до v2 (м/с)
  function tCoast(v1, v2, p) {
    const a = Math.sqrt(p.k / p.F0);
    return p.me / Math.sqrt(p.F0 * p.k) * (Math.atan(v1 * a) - Math.atan(v2 * a));
  }
  // Путь — численно
  function sCoast(v1, v2, p) {
    let v = v1, s = 0; const dt = 0.01;
    while (v > v2) { s += v * dt; v -= (p.F0 + p.k * v * v) / p.me * dt; }
    return s;
  }
  function curve(p) {
    const pts = []; let v = 110 / 3.6, t = 0; const dt = 0.2;
    while (v > 5 / 3.6) { pts.push([t, v * 3.6]); v -= (p.F0 + p.k * v * v) / p.me * dt; t += dt; }
    return pts;
  }
  function el(tag, attrs, parent, text) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    parent.appendChild(e); return e;
  }
  function draw() {
    const p = params(), svg = $("cd-plot");
    svg.innerHTML = "";
    const x0 = 45, y0 = 205, W = 400, tmax = 140, sx = (W - x0) / tmax, sy = 180 / 110;
    el("line", { x1: x0, y1: y0, x2: W, y2: y0, class: "axis" }, svg);
    el("line", { x1: x0, y1: y0, x2: x0, y2: 15, class: "axis" }, svg);
    for (let t = 0; t <= tmax; t += 20) el("text", { x: x0 + t * sx, y: y0 + 16, class: "lbl", "text-anchor": "middle" }, svg, t);
    for (let v = 0; v <= 100; v += 20) el("text", { x: x0 - 6, y: y0 - v * sy + 4, class: "lbl", "text-anchor": "end" }, svg, v);
    el("text", { x: W, y: y0 + 32, class: "lbl", "text-anchor": "end" }, svg, "время, с");
    el("text", { x: x0 + 4, y: 14, class: "lbl" }, svg, "скорость, км/ч");
    const d = curve(p).map((q, i) => (i ? "L" : "M") + (x0 + q[0] * sx).toFixed(1) + "," + (y0 - q[1] * sy).toFixed(1)).join("");
    el("path", { d, class: "curve" }, svg);
    $("cd-table").innerHTML = intervals.map(([a, b]) =>
      `<tr><td>${a} → ${b}</td><td>${tCoast(a / 3.6, b / 3.6, p).toFixed(1)}</td><td>${Math.round(sCoast(a / 3.6, b / 3.6, p))}</td></tr>`).join("");
  }
  ["cd-m", "cd-cxa", "cd-f", "cd-rho", "cd-delta"].forEach(id => $(id).addEventListener("input", draw));
  draw();
})();
