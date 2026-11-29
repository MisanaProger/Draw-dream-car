"""Глава 1.3. Бенчмарк: удельные показатели, CₓA по максимальной скорости, масса.

Пишет docs/assets/data/benchmark.json для диаграммы на сайте.
Запуск:  python models/scripts/benchmark.py
"""
import json
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
bm = yaml.safe_load((ROOT / "models" / "reference" / "benchmark.yaml").read_text(encoding="utf-8"))["cars"]
tz = yaml.safe_load((ROOT / "models" / "project" / "requirements.yaml").read_text(encoding="utf-8"))
req = {r["id"]: r for r in tz["requirements"]}

G, RHO, ETA = 9.81, 1.225, 0.90
LOAD = 150          # водитель и испытатель с аппаратурой при замере Vmax, кг (оценка)
F_MODERN, F_2101 = 0.013, 0.015  # сопротивление качению на высокой скорости (оценка)

# Площадь миделя по габаритам: A = k·W·H. k калибруем на эталоне 2101 (Cₓ и CₓA известны).
ref = bm["vaz2101"]
K_AREA = ref["cxa"] / ref["cx"] / (ref["width"] * ref["height"] / 1e6)


def cxa_from_vmax(p_kw, m, v_kmh, f):
    """На максимальной скорости вся мощность уходит на качение и воздух."""
    v = v_kmh / 3.6
    return (p_kw * 1000 * ETA / v - m * G * f) / (0.5 * RHO * v**2)


def derived(c, key):
    d = {}
    d["footprint"] = c["length"] * c["width"] / 1e6
    d["kg_m2"] = c["mass"] / d["footprint"]
    d["kw_t"] = c["power_kw"] / c["mass"] * 1000
    d["area"] = K_AREA * c["width"] * c["height"] / 1e6
    if c.get("vmax"):
        f = F_2101 if key == "vaz2101" else F_MODERN
        d["cxa_vmax"] = cxa_from_vmax(c["power_kw"], c["mass"] + LOAD, c["vmax"], f)
        d["cxa_lo"] = cxa_from_vmax(c["power_kw"], c["mass"] + LOAD, c["vmax"], f + 0.003)
        d["cxa_hi"] = cxa_from_vmax(c["power_kw"], c["mass"] + LOAD, c["vmax"], f - 0.003)
        d["cx_vmax"] = d["cxa_vmax"] / d["area"]
    return d


def two_point_vesta():
    """Попытка найти и f, и CₓA по двум максимальным скоростям Vesta CNG (бензин и метан)."""
    c = bm["vesta_cng"]
    m = c["mass"] + LOAD
    rows, out = [], []
    for dv in (0, 1):
        v1, v2 = (c["vmax"] + dv) / 3.6, c["vmax_gas"] / 3.6
        a = np.array([[m * G * v1, 0.5 * RHO * v1**3], [m * G * v2, 0.5 * RHO * v2**3]])
        b = np.array([c["power_kw"], c["power_kw_gas"]]) * 1000 * ETA
        f, cxa = np.linalg.solve(a, b)
        rows.append((c["vmax"] + dv, f, cxa))
        out.append(np.linalg.cond(a / a.max(axis=0)))
    return rows, out[0]


def mass_fit(keys):
    x = np.array([bm[k]["length"] * bm[k]["width"] / 1e6 for k in keys])
    y = np.array([bm[k]["mass"] for k in keys])
    a, b = np.polyfit(x, y, 1)
    return a, b, np.corrcoef(x, y)[0, 1]


if __name__ == "__main__":
    print(f"Калибровка миделя на 2101: A = {K_AREA:.3f}·W·H\n")
    print(f"{'машина':<22}{'м²':>6}{'кг/м²':>7}{'кВт/т':>7}{'A, м²':>7}{'CₓA':>6}{'диапазон':>13}{'Cₓ':>6}")
    table = {}
    for key, c in bm.items():
        d = derived(c, key)
        table[key] = d
        line = f"{c['name']:<22}{d['footprint']:>6.2f}{d['kg_m2']:>7.0f}{d['kw_t']:>7.1f}{d['area']:>7.2f}"
        if "cxa_vmax" in d:
            line += f"{d['cxa_vmax']:>6.2f}{d['cxa_lo']:>7.2f}–{d['cxa_hi']:.2f}{d['cx_vmax']:>6.2f}"
        print(line)

    print("\nДве точки Vesta CNG (Vmax на бензине и на метане) → f и CₓA:")
    rows, cond = two_point_vesta()
    for v, f, cxa in rows:
        print(f"  Vmax на бензине {v} км/ч → f = {f:.3f}, CₓA = {cxa:.2f}")
    print(f"  число обусловленности системы ≈ {cond:.0f}")

    modern = ["granta", "vesta", "cobalt", "onix"]
    a, b, r = mass_fit(modern)
    print(f"\nМасса современных седанов: m = {a:.0f}·(L·W) + {b:.0f} кг, r = {r:.2f}")
    print(f"  прогноз для 2101: {a * ref['length'] * ref['width'] / 1e6 + b:.0f} кг (паспорт {ref['mass']})")
    print(f"  средняя «плотность» современных: {np.mean([table[k]['kg_m2'] for k in modern]):.0f} кг/м², 2101: {table['vaz2101']['kg_m2']:.0f}")

    # Цена метана в килограммах: Vesta CNG против Vesta
    dm = bm["vesta_cng"]["mass"] - bm["vesta"]["mass"]
    gas_need = req["R-ECO-02"]["target"]["value"] * 7.1 / 100
    print(f"\nМетан у Vesta: +{dm} кг на 22 м³ → {dm / 22:.1f} кг/м³")
    for L, W in ((4.40, 1.75),):
        m_petrol = a * L * W + b
        m_cng = m_petrol + dm / 22 * gas_need
        print(f"  седан {L}×{W} м: бензин ≈ {m_petrol:.0f} кг, с {gas_need:.1f} м³ метана ≈ {m_cng:.0f} кг "
              f"(цель R-MASS-01 {req['R-MASS-01']['target']['value']}, порог {req['R-MASS-01']['threshold']['value']})")

    # Данные для диаграммы
    pts = []
    for key, c in bm.items():
        d = table[key]
        pts.append({"id": key, "name": c["name"], "short": c.get("short", c["name"]), "mass": c["mass"], "kw_t": round(d["kw_t"], 1),
                    "t100": c.get("t100"), "trunk": c.get("trunk"), "clearance": c.get("clearance"),
                    "footprint": round(d["footprint"], 2), "fuel": c.get("fuel_l100"),
                    "cxa": round(d["cxa_vmax"], 2) if "cxa_vmax" in d else None, "ref": key == "vaz2101"})
    target = {"id": "target", "name": "Наша цель", "short": "Цель", "target": True,
              "mass": req["R-MASS-01"]["target"]["value"],
              "kw_t": round(73 / req["R-MASS-01"]["target"]["value"] * 1000, 1),
              "t100": req["R-PERF-01"]["target"]["value"], "trunk": req["R-PAS-02"]["target"]["value"],
              "clearance": req["R-DUR-03"]["target"]["value"], "footprint": None,
              "fuel": 6.5, "cxa": req["R-AERO-01"]["target"]["value"]}
    pts.append(target)
    out = ROOT / "docs" / "assets" / "data" / "benchmark.json"
    out.write_text(json.dumps(pts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {out.relative_to(ROOT)}")
