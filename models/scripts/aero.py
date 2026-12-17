"""Глава 3.3. Аэродинамика: проверка метода на теле Ахмеда, Cx нашей машины, бюджет сопротивления, расход.

Сначала расчёты обтекания (долго, OpenFOAM):
    python models/scripts/aero_cfd.py ahmed25
    python models/scripts/aero_cfd.py car
    python models/scripts/aero_cfd.py car_<вариант>     (варианты — в aero.yaml)
Потом этот скрипт (быстро): читает models/cfd/results/*.json, пишет docs/assets/data/aero.json.
"""
import importlib.util
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
AE = yaml.safe_load((ROOT / "models" / "project" / "aero.yaml").read_text(encoding="utf-8"))
RES = ROOT / "models" / "cfd" / "results"
spec = importlib.util.spec_from_file_location("bu", ROOT / "models" / "scripts" / "budgets.py")
BU = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BU)
REQ = BU.req
PART_NAMES = {"front": "нос и капот", "cabin": "стёкла и крыша", "sides": "боковины", "rear": "корма",
              "under": "днище и арки", "wheelF": "передние колёса", "wheelR": "задние колёса"}


def load(name):
    f = RES / f"{name}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def budget(car, k_cal=1.0, measures=False):
    A = car["Aref_full"]
    cx_body = car["total"]["Cd"] * k_cal
    rows = [("кузов и колёса (расчёт)", cx_body * A)]
    dcx_sum = 0.0
    for key, a in AE["addons"].items():
        if "dcx" in a:
            dcx = AE["measures"][key]["to"] if measures and key in AE.get("measures", {}) else a["dcx"]
            text = AE["measures"][key]["text"] if measures and key in AE.get("measures", {}) else a["text"]
            rows.append((text, dcx * A))
            dcx_sum += dcx
        else:
            rows.append((a["text"], a["dcxa"]))
    cxa = sum(r[1] for r in rows)
    return rows, cxa


if __name__ == "__main__":
    out = {}
    ah = load("ahmed25")
    exp = AE["ahmed"]["exp_cd"]["25"]
    k_cal = 1.0
    if ah:
        print("=== 1. Проверка метода: тело Ахмеда, корма 25° ===")
        t = ah["total"]
        e_mean = sum(exp.values()) / len(exp)
        k_cal = e_mean / t["Cd"]
        print(f"  сетка {ah['cells']:,} ячеек (половина тела)".replace(",", " "))
        print(f"  расчёт: Cx = {t['Cd']:.3f} (давление {t['Cd_p']:.3f} + трение {t['Cd_v']:.3f}); разброс за последние записи {t['Cd_spread']:.3f}")
        print(f"  эксперимент: Ahmed 1984 — {exp['ahmed1984']}, Meile 2011 — {exp['meile2011']}; среднее {e_mean:.3f}")
        print(f"  ошибка расчёта {t['Cd'] / e_mean - 1:+.1%}; трение по Ахмеду {AE['ahmed']['exp_parts_25']['friction']}, в расчёте {t['Cd_v']:.3f}")
        print(f"  поправочный множитель метода k = {k_cal:.3f}")
        out["ahmed"] = {"cd": t["Cd"], "cd_p": t["Cd_p"], "cd_v": t["Cd_v"], "exp": exp, "k": k_cal,
                        "history": ah["history"], "cells": ah["cells"]}

    car = load("car")
    if car:
        print("\n=== 2. Наша машина: расчёт обтекания ===")
        t = car["total"]
        A = car["Aref_full"]
        print(f"  сетка {car['cells']:,} ячеек (половина машины); скорость {car['U']} м/с;".replace(",", " ")
              + f" лобовая площадь без зеркал {A:.3f} м²")
        print(f"  Cx = {t['Cd']:.3f} (давление {t['Cd_p']:.3f} + трение {t['Cd_v']:.3f}), разброс {t['Cd_spread']:.3f};"
              f" CxA = {t['Cd'] * A:.3f} м²; подъёмная сила Cz = {t['Cl']:.3f}")
        print(f"  с поправкой метода k = {k_cal:.3f}: Cx = {t['Cd'] * k_cal:.3f}")
        print(f"  {'часть':<18}{'Cx':>8}{'доля':>7}{'давл.':>8}{'трение':>8}{'Cz':>8}")
        parts = []
        for n, nm in PART_NAMES.items():
            p = car[n]
            parts.append({"key": n, "name": nm, "cd": p["Cd"], "cd_p": p["Cd_p"], "cd_v": p["Cd_v"], "cl": p["Cl"]})
            print(f"  {nm:<18}{p['Cd']:>8.3f}{p['Cd'] / t['Cd']:>7.0%}{p['Cd_p']:>8.3f}{p['Cd_v']:>8.3f}{p['Cl']:>8.3f}")

        print("\n=== 3. Бюджет сопротивления ===")
        tgt, thr = REQ["R-AERO-01"]["target"]["value"], REQ["R-AERO-01"]["threshold"]["value"]
        budgets = {}
        final_key = AE.get("decision", "car_nose")
        for key, label, meas in (("car", "эскиз гл. 3.1", False), ("car_nose", "новый нос", False),
                                 ("car_final", "нос и крышка багажника 1100 мм (не принят)", False), (final_key, "решение: форма и пакет мер", True)):
            r = car if key == "car" else load(key)
            if not r:
                continue
            bkey = "decision" if meas else key
            rows, cxa = budget(r, k_cal, meas)
            _, cxa_raw = budget(r, 1.0, meas)
            A_tot = r["Aref_full"] + 0.04
            verdict = "цель" if cxa <= tgt else ("порог" if cxa <= thr else "НЕ ПРОХОДИТ")
            print(f"  --- {label}: Cx расчёта {r['total']['Cd']:.3f}, с поправкой {r['total']['Cd'] * k_cal:.3f}")
            for nm, v in rows:
                print(f"    {nm:<62}{v:>7.3f} м²")
            print(f"    ИТОГО CxA = {cxa:.3f} м² (без поправки метода {cxa_raw:.3f}); Cx = {cxa / A_tot:.3f} при A = {A_tot:.2f} м²"
                  f" → R-AERO-01 (цель {tgt}, порог {thr}): {verdict}")
            budgets[bkey] = {"label": label, "rows": [{"name": n, "cxa": v} for n, v in rows], "cxa": cxa,
                            "cxa_raw": cxa_raw, "A_tot": A_tot, "verdict": verdict}
        best = budgets["decision"]
        cxa = best["cxa"]
        A_tot = best["A_tot"]
        addon = sum(r["cxa"] for r in best["rows"][1:])
        need = (tgt - (best["cxa"] - addon)) if best["cxa"] > tgt else None
        print(f"  запас до цели {tgt - cxa:+.3f} м², до порога {thr - cxa:+.3f} м²")

        print("\n=== 4. Что это значит для расхода ===")
        E = BU.E
        m = REQ["R-MASS-01"]["target"]["value"] + E["test_load_kg"]
        fuel_rows = []
        for nm, c in (("цель R-AERO-01", tgt), ("эскиз гл. 3.1", budgets["car"]["cxa"]), ("решение", cxa)):
            h = BU.l100_hwy(m, c)[0]
            mx = BU.mixed(m, c)
            fuel_rows.append({"name": nm, "cxa": c, "hwy": h, "mixed": mx, "m3": mx * E["m3_per_l"]})
            print(f"  {nm:<16} CxA {c:.3f}: загород (90 км/ч) {h:.2f} л/100 км, смешанный {mx:.2f} л = {mx * E['m3_per_l']:.2f} м³ метана")
        f_roll = E["f"]
        print(f"  решение, {'км/ч':>6}{'воздух, кВт':>13}{'качение, кВт':>14}{'доля воздуха':>14}")
        speeds = []
        for v in AE["fuel_speeds"]:
            vs = v / 3.6
            pa = 0.5 * BU.RHO * cxa * vs ** 3 / 1000
            pr = m * BU.G * f_roll * vs / 1000
            speeds.append({"v": v, "pa": pa, "pr": pr})
            print(f"  {v:>14}{pa:>13.1f}{pr:>14.1f}{pa / (pa + pr):>14.0%}")
        out["car"] = {"cd": t["Cd"], "cd_p": t["Cd_p"], "cd_v": t["Cd_v"], "cl": t["Cl"], "A": A, "A_tot": A + 0.04,
                      "parts": parts, "history": car["history"], "cells": car["cells"], "U": car["U"]}
        out["budgets"] = budgets
        out["limits"] = {"target": tgt, "threshold": thr, "k": k_cal}
        out["fuel"] = {"m": m, "f": f_roll, "rho": BU.RHO, "g": BU.G, "speeds": speeds, "rows": fuel_rows}

    vars_ = []
    for name, v in AE.get("variants", {}).items():
        r = load(name)
        if r and car:
            d = r["total"]["Cd"] * r["Aref_full"] - car["total"]["Cd"] * car["Aref_full"]
            vars_.append({"name": name, "text": v["text"], "cd": r["total"]["Cd"], "A": r["Aref_full"],
                          "cda": r["total"]["Cd"] * r["Aref_full"], "dcda": d, "spread": r["total"]["Cd_spread"],
                          "parts": {k: r[k]["Cd"] for k in PART_NAMES}})
    if vars_:
        print("\n=== 5. Варианты формы ===")
        for v in vars_:
            print(f"  {v['text']:<58} Cx {v['cd']:.3f} ± {v['spread'] / 2:.3f}, CxA {v['cda']:.3f} ({v['dcda']:+.3f} м²)")
            print("    " + ", ".join(f"{PART_NAMES[k]} {c:.3f}" for k, c in v["parts"].items()))
        out["variants"] = vars_

    path = ROOT / "docs" / "assets" / "data" / "aero.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
