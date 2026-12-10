"""Глава 2.4. Системы и интерфейсы, тип газовых баллонов, общий интерфейс отсека, ворота части II.

1. Матрица связей (DSM): кто с кем связан и чем; общие и вариантные интерфейсы семейства.
2. Газовые баллоны: толщина стенки из условия прочности, масса на литр (проверка на данных),
   объём в габаритах главы 2.2, запас хода, масса и цена по типам.
3. Общий интерфейс отсека: болты к порогам — сколько нужно по прочности и сколько по жёсткости.
4. Эталон 2101: та же матрица для «копейки».
5. Ворота части II: у каждой системы есть объём, масса и требования.

Запуск:  python models/scripts/systems.py
Пишет docs/assets/data/systems.json для виджета «Матрица связей».
"""
import json
import math
from itertools import combinations
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PR = ROOT / "models" / "project"
S = yaml.safe_load((PR / "systems.yaml").read_text(encoding="utf-8"))
TZ = yaml.safe_load((PR / "requirements.yaml").read_text(encoding="utf-8"))
PT = yaml.safe_load((PR / "powertrains.yaml").read_text(encoding="utf-8"))
SYS, VAR, CY, BM = S["systems"], S["variants"], S["cylinders"], S["bay_mount"]
TYPES = {"M": "механика", "E": "12 В", "H": "высокое напряжение", "T": "тепло", "G": "газ и топливо", "D": "данные"}
G = 9.81


def has(system, variant):
    v = SYS[system]["variants"]
    return v == "all" or variant in v


def links(variant=None, systems=None, drop=()):
    out = []
    for a, b, t in S["interfaces"]:
        if systems is not None and (a not in systems or b not in systems):
            continue
        if variant is not None and not (has(a, variant) and has(b, variant)):
            continue
        t = "".join(c for c in t if c not in drop)
        if t:
            out.append((a, b, t))
    return out


# ---------- 2. Баллоны ----------
def wall(tp, od=CY["od"]):
    """Толщина и «поверхностная плотность» стенки (Σρ·t, г/см³·мм) по формуле котла: t = p_разр·r / σ."""
    p_b = CY["working_bar"] * CY["burst_ratio"] / 10        # МПа
    t_tot, rho_t, parts = 0.0, 0.0, []
    for L in tp["layers"]:
        if "uts" in L:
            t = p_b * (od / 2) / L["uts"] * L.get("share", 1.0)
        else:
            t = L["t"]
        t_tot += t
        rho_t += L["rho"] * t
        parts.append((L["name"], t))
    return t_tot, rho_t, parts


def cyl(tp, od, length):
    t, rho_t, _ = wall(tp, od)
    d = od - 2 * t
    body = max(length - CY["valve"] - d, 0)
    v = (math.pi / 4 * d ** 2 * body + math.pi / 6 * d ** 3) / 1e6               # л
    # масса оболочки: цилиндр + две полусферы; в сфере напряжение p·r/(2t), поэтому днищу хватает половины толщины
    m = (math.pi * od * body * rho_t + math.pi * od ** 2 * rho_t / 2) / 1e6     # г/см³ · мм · мм² → кг
    return v, m


def kg_per_l_tube(tp, od=CY["od"]):
    """Масса на литр длинного баллона без днищ: 4·Σρt·D / d²."""
    t, rho_t, _ = wall(tp, od)
    d = od - 2 * t
    return 4 * rho_t * od / d ** 2


# ---------- 3. Отсек ----------
def bay_bolts():
    b = BM["bolt"]
    cap = BM["shear_factor"] * b["fub_mpa"] * b["as_mm2"] / BM["safety"] / 1000      # кН на болт
    bat60 = PT["variants"]["bev60"]["battery"]["kwh"] * 1000 / PT["batteries"]["ev"]["wh_per_kg"]
    cng = 102 * 0.80 + BM["gas_kg"] + BM["frame_kg"]
    rows = []
    for name, m in (("батарея 60 кВт·ч", bat60), ("батарея 40 кВт·ч", 40e3 / PT["batteries"]["ev"]["wh_per_kg"]),
                    ("баллоны с газом и рамой", cng)):
        f = m * BM["accel_long_g"] * G / 1000
        rows.append((name, m, f, math.ceil(f / cap)))
    n_stiff = 2 * (BM["length_mm"] // BM["pitch_mm"] + 1)
    return cap, rows, n_stiff


if __name__ == "__main__":
    names = list(SYS)
    print("=== 1. Матрица связей ===")
    allL = links()
    print(f"  систем {len(names)}, связей {len(allL)}; по типам: " +
          ", ".join(f"{TYPES[k]} {sum(k in t for *_, t in allL)}" for k in TYPES))
    deg = {n: sum(n in (a, b) for a, b, _ in allL) for n in names}
    print("  больше всего связей: " + ", ".join(f"{n} {d}" for n, d in sorted(deg.items(), key=lambda x: -x[1])[:4]))
    per = {}
    for v in VAR:
        per[v] = {(a, b) for a, b, _ in links(v)}
        print(f"  {v:<7}: систем {sum(has(n, v) for n in names)}, связей {len(per[v])}")
    common = set.intersection(*per.values())
    union = set.union(*per.values())
    print(f"  общих для всех вариантов связей {len(common)} из {len(union)};"
          f" меняются от варианта к варианту {len(union) - len(common)}")
    var_body = [(a, b) for a, b in union - common if "кузов" in (a, b) or "платформа и подвеска" in (a, b)]
    print("  вариантные связи с кузовом и платформой (их делаем одинаковыми «разъёмами»): " +
          "; ".join(f"{a} — {b}" for a, b in sorted(var_body)))

    print("\n=== 2. Газовые баллоны: стенка, масса, объём ===")
    p_b = CY["working_bar"] * CY["burst_ratio"] / 10
    print(f"  рабочее {CY['working_bar']} бар, разрушающее ≥ {CY['burst_ratio']} × → {p_b:.0f} МПа; Ø{CY['od']} мм")
    print(f"  {'тип':<42}{'стенка':>7}{'кг/л':>7}{'данные':>8}{'объём':>8}{'масса':>7}{'запас хода':>12}{'цена':>6}")
    cyl_rows = {}
    for k, tp in CY["types"].items():
        t, rho_t, parts = wall(tp)
        kgl = kg_per_l_tube(tp)
        v = m = 0.0
        for n, length in CY["layout"]:
            vi, mi = cyl(tp, CY["od"], length)
            v += n * vi
            m += n * mi
        rng = CY["range_km"] * v / CY["need_l"]
        cyl_rows[k] = {"t": t, "kgl": kgl, "v": v, "m": m, "range": rng, "cost": tp["cost_rel"]}
        print(f"  {tp['text']:<42}{t:>6.1f}м{kgl:>7.2f}{tp['data_kg_per_l']:>8.2f}{v:>7.0f}л{m:>6.0f}кг{rng:>9.0f} км{tp['cost_rel']:>6.1f}")
        if len(parts) > 1:
            print("      слои: " + ", ".join(f"{nm} {tt:.1f} мм" for nm, tt in parts))
    t1, t4 = cyl_rows["type1_light"], cyl_rows["type4"]
    print(f"  тип 4 против облегчённой стали: −{t1['m'] - t4['m']:.0f} кг, но −{t1['v'] - t4['v']:.0f} л газа"
          f" (−{(1 - t4['v'] / t1['v']) * 100:.0f} %): толстая стенка в тех же габаритах")
    thr = next(r for r in TZ["requirements"] if r["id"] == "R-ECO-02")["threshold"]["value"]
    print(f"  запас хода на типе 4: {t4['range']:.0f} км при пороге R-ECO-02 {thr} км")
    budget = 102 * CY["types"]["type1_light"]["data_kg_per_l"]
    print(f"  облегчённая сталь: {t1['m']:.0f} кг при бюджете главы 1.5 {budget:.0f} кг (горловина и утолщения днищ — сверх расчёта)")

    print("\n=== 3. Общий интерфейс отсека: крепление к порогам ===")
    cap, rows, n_stiff = bay_bolts()
    b = BM["bolt"]
    print(f"  болт {b['size']} класса {b['class']}: срез {BM['shear_factor']}·{b['fub_mpa']}·{b['as_mm2']} / {BM['safety']}"
          f" = {cap:.1f} кН (допущение: {BM['accel_long_g']} g вперёд и назад, {BM['accel_lat_g']} g вбок)")
    for name, m, f, n in rows:
        print(f"  {name:<26}{m:>5.0f} кг → {f:>5.0f} кН → по прочности нужно болтов: {n}")
    print(f"  по жёсткости (шаг {BM['pitch_mm']} мм вдоль {BM['length_mm']} мм с двух сторон): {n_stiff} болтов —"
          f" число задаёт жёсткость, а не прочность")

    print("\n=== 4. Эталон 2101 ===")
    r = S["reference_2101"]
    l01 = links(systems=r["systems"], drop=r["drop_types"])
    ours = links("bifuel")
    print(f"  2101: систем {len(r['systems'])}, связей {len(l01)}; наша версия с метаном: систем"
          f" {sum(has(n, 'bifuel') for n in names)}, связей {len(ours)}")
    print(f"  связи «данные» у 2101: 0; у нас {sum('D' in t for *_, t in ours)} — бортсеть стала нервной системой машины")

    print("\n=== 5. Ворота части II ===")
    reqs = {n: [q["id"] for q in TZ["requirements"] if n in q.get("systems", [])] for n in names}
    ok_all = True
    print(f"  {'система':<22}{'масса, кг':>10}{'треб.':>7}{'связей':>8}  объём")
    for n in names:
        ok = SYS[n]["mass"] > 0 and bool(SYS[n]["zone"]) and len(reqs[n]) > 0
        ok_all &= ok
        print(f"  {n:<22}{SYS[n]['mass']:>10}{len(reqs[n]):>7}{deg[n]:>8}  {SYS[n]['zone']}{'' if ok else '  ← НЕТ'}")
    print(f"  у каждой системы есть объём, масса и требования: {'да' if ok_all else 'нет'}")

    out = {"systems": names, "variants": VAR, "has": {n: [v for v in VAR if has(n, v)] for n in names},
           "links": [[a, b, t] for a, b, t in allL], "types": TYPES,
           "cylinders": {k: {kk: round(vv, 2) for kk, vv in r_.items()} | {"text": CY["types"][k]["text"]}
                         for k, r_ in cyl_rows.items()}}
    path = ROOT / "docs" / "assets" / "data" / "systems.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
