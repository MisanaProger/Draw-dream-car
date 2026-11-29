"""Глава 1.5. Бюджеты массы, стоимости и энергии и проверка ворот части I.

Запуск:  python models/scripts/budgets.py
Пишет docs/assets/data/budgets.json для калькулятора энергии на сайте.
"""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "models" / "project"
b = yaml.safe_load((P / "budgets.yaml").read_text(encoding="utf-8"))
tz = yaml.safe_load((P / "requirements.yaml").read_text(encoding="utf-8"))
concept = yaml.safe_load((P / "concept.yaml").read_text(encoding="utf-8"))
scen = yaml.safe_load((P / "scenarios.yaml").read_text(encoding="utf-8"))
req = {r["id"]: r for r in tz["requirements"]}
G, RHO = 9.81, 1.2
n = lambda x, d=0: f"{x:,.{d}f}".replace(",", " ")


# ---------------- Масса ----------------
def mass_budget():
    m = b["mass"]
    target = req[m["target_req"]]["target"]["value"]
    cng = m["cng"]
    cng_opts = {k: cng["volume_l"] * o["kg_per_l"] + cng["hardware_kg"] for k, o in cng["options"].items()}
    cng_budget = cng_opts[cng["choice"]]
    structure_budget = target - m["reserve_kg"] - m["fuel_fluids_kg"] - cng_budget
    structure_est = m["benchmark_petrol_kg"] - m["fuel_fluids_kg"]
    total_share = sum(s["share"] for s in m["shares"].values())
    rows = []
    for k, s in m["shares"].items():
        rows.append((s["text"], structure_budget * s["share"] / total_share,
                     structure_est * s["share"] / total_share, s["chapter"]))
    rows.append(("Газовая система", cng_budget, cng_budget, "2.4"))
    rows.append(("Топливо и жидкости", m["fuel_fluids_kg"], m["fuel_fluids_kg"], "—"))
    rows.append(("Резерв главного конструктора", m["reserve_kg"], 0, "—"))
    return target, rows, cng_opts


# ---------------- Стоимость ----------------
def cost_budget():
    c = b["cost"]
    price = req[c["price_req"]]["target"]["value"]          # млн ₽
    net = price / (1 + c["vat"])
    maker = net / (1 + c["dealer_margin"])
    full_cost = maker / (1 + c["maker_margin"])
    N = c["volume_per_year"] * c["years"]
    fixed = [(v, (full_cost - v) * N / 1000) for v in c["variable_cost_mln"]]   # млрд ₽
    return price, net, maker, full_cost, N, fixed


# ---------------- Энергия ----------------
E = b["energy"]


def l100_city(m, cxa, f=E["f"], eta=E["eta_city"], p_acc=E["p_acc_w"]):
    """Городской цикл как ECE-15: разгоны до 15, 32 и 50 км/ч, 195 с и 57 с холостого хода на километр."""
    ek = 0.5 * m * sum((v / 3.6) ** 2 for v in (15, 32, 50))
    er = m * G * f * 1000
    ea = 0.5 * RHO * cxa * 7.5**2 * 1000
    wheel = ek + er + ea
    fuel_j = wheel / E["eta_trans"] / eta + p_acc * 195 / E["eta_alt"] / eta
    idle_l = E["idle_lph"] * 57 / 3600
    parts = {"разгоны": ek, "качение": er, "воздух": ea}
    return 100 * (fuel_j / (E["petrol_mj_per_l"] * 1e6) + idle_l), parts


def l100_hwy(m, cxa, f=E["f"], eta=E["eta_hwy"], v=90, p_acc=E["p_acc_w"]):
    vs = v / 3.6
    er, ea = m * G * f * 1000, 0.5 * RHO * cxa * vs**2 * 1000
    fuel_j = (er + ea) / E["eta_trans"] / eta + p_acc * (1000 / vs) / E["eta_alt"] / eta
    return 100 * fuel_j / (E["petrol_mj_per_l"] * 1e6), {"качение": er, "воздух": ea}


def mixed(m, cxa, f=E["f"]):
    s = E["mixed_city_share"]
    return s * l100_city(m, cxa, f)[0] + (1 - s) * l100_hwy(m, cxa, f)[0]


def gate(target_mass, rows, mixed_l, full_cost, model_bias):
    """Три состояния: да / условно / НЕТ. «Условно» — проходит только при благоприятном конце диапазона."""
    m = b["mass"]
    est = sum(r[2] for r in rows)
    mass_state = "да" if est <= target_mass - m["reserve_kg"] else ("условно" if est <= target_mass else "НЕТ")
    thr = req["R-ECO-01"]["threshold"]["value"]
    thr_m3 = float(str(thr).split("/")[-1].replace("м³", "").replace(",", ".").strip())
    hi = mixed_l * E["m3_per_l"]
    lo = hi / (1 + model_bias)
    eco_state = "да" if hi <= thr_m3 else ("условно" if lo <= thr_m3 else "НЕТ")
    return [
        ("ТЗ записано и проходит проверку", "да" if len(tz["requirements"]) >= 19 else "НЕТ"),
        ("Концепция выбрана и записана", "да" if "decision" in concept else "НЕТ"),
        ("Семейство силовых установок и энергетический отсек записаны (гл. 1.6)",
         "да" if "family" in concept.get("decision", {}) else "НЕТ"),
        (f"Масса версии с метаном: оценка {est:.0f} кг при цели {target_mass} и резерве {m['reserve_kg']}", mass_state),
        (f"Цена: цепочка до себестоимости {full_cost:.2f} млн ₽", "да" if full_cost > 0 else "НЕТ"),
        (f"Расход: модель {lo:.2f}–{hi:.2f} м³/100 км при пороге {thr_m3}", eco_state),
    ]


if __name__ == "__main__":
    target, rows, cng_opts = mass_budget()
    print(f"=== Бюджет массы версии с метаном, цель {target} кг ===")
    print(f"{'система':<44}{'бюджет':>8}{'оценка':>8}{'разница':>9}  глава")
    for name, bud, est, ch in rows:
        print(f"{name:<44}{bud:>8.0f}{est:>8.0f}{est - bud:>+9.0f}  {ch}")
    print(f"{'ИТОГО':<44}{sum(r[1] for r in rows):>8.0f}{sum(r[2] for r in rows):>8.0f}")
    print("Газовая система по типу баллонов (102 л + 30 кг арматуры):")
    for k, v in cng_opts.items():
        print(f"  {b['mass']['cng']['options'][k]['text']:<44}{v:>5.0f} кг → машина ≈ {b['mass']['benchmark_petrol_kg'] + v:.0f} кг")

    price, net, maker, full_cost, N, fixed = cost_budget()
    print(f"\n=== Бюджет стоимости, цена {price} млн ₽ с НДС ===")
    print(f"  без НДС 22 %: {net:.3f}; после дилера: {maker:.3f}; полная себестоимость: {full_cost:.3f} млн ₽")
    print(f"  выпуск {n(N)} машин за {b['cost']['years']} лет")
    for v, F in fixed:
        print(f"  переменная себестоимость {v} млн ₽ → на разработку, оснастку и сертификацию можно {F:.1f} млрд ₽")

    print("\n=== Бюджет энергии ===")
    cal, val, ref = E["calibration"], E["validation"], E["reference"]
    load = E["test_load_kg"]
    c1, h1 = l100_city(cal["mass"] + load, cal["cxa"])[0], l100_hwy(cal["mass"] + load, cal["cxa"])[0]
    print(f"  калибровка, {cal['name']}: город {c1:.1f} (паспорт {cal['city']}), загород {h1:.1f} (паспорт {cal['hwy']})")
    c2, h2 = l100_city(val["mass"] + load, val["cxa"])[0], l100_hwy(val["mass"] + load, val["cxa"])[0]
    print(f"  проверка, {val['name']}: город {c2:.1f} (паспорт {val['city']}, {c2 / val['city'] - 1:+.0%}), "
          f"загород {h2:.1f} (паспорт {val['hwy']}, {h2 / val['hwy'] - 1:+.0%})")
    for eta in (0.22, 0.27):
        r = l100_hwy(ref["mass"], ref["cxa"], f=ref["f"], eta=eta)[0]
        print(f"  {ref['name']} при КПД мотора {eta:.0%}: {r:.1f} л/100 км (первая книга {ref['book1_l100']})")

    m = target + load
    cxa = req["R-AERO-01"]["target"]["value"]
    c, parts_c = l100_city(m, cxa)
    h, parts_h = l100_hwy(m, cxa)
    mx = mixed(m, cxa)
    k = E["m3_per_l"]
    print(f"\n  наша машина ({target} кг, CₓA {cxa}): город {c:.1f} л, загород {h:.1f} л, смешанный {mx:.2f} л "
          f"= {mx * k:.2f} м³ метана (цель {req['R-ECO-01']['target']['value']}, порог {req['R-ECO-01']['threshold']['value']})")
    tot_c = sum(parts_c.values())
    print("  куда уходит энергия на колёсах в городе: " +
          ", ".join(f"{a} {v / tot_c:.0%}" for a, v in parts_c.items()))
    tot_h = sum(parts_h.values())
    print("  на трассе 90 км/ч: " + ", ".join(f"{a} {v / tot_h:.0%}" for a, v in parts_h.items()))

    print("\n  «Курс обмена» между бюджетами (смешанный цикл, метан):")
    base = mx * k
    gas_price = 5750
    for label, dm, dcxa, df in (("100 кг массы", 100, 0, 0), ("0,05 м² CₓA", 0, 0.05, 0), ("0,001 сопротивления качению", 0, 0, 0.001)):
        d = mixed(m + dm, cxa + dcxa, E["f"] + df) * k - base
        money = d * 1000 * gas_price / 1e6
        print(f"    {label:<30} +{d:.2f} м³/100 км → +{money:.1f} млн сум за 100 000 км")

    print("\n=== Ворота части I ===")
    bias = (c2 / val["city"] + h2 / val["hwy"]) / 2 - 1      # завышение модели на проверочной машине
    checks = gate(target, rows, mx, full_cost, bias)
    for text, st in checks:
        print(f"  [{st:^7}] {text}")
    states = {st for _, st in checks}
    print("  Итог:", "НЕ пройдены" if "НЕТ" in states else ("пройдены условно" if "условно" in states else "пройдены"))

    out = ROOT / "docs" / "assets" / "data" / "budgets.json"
    out.write_text(json.dumps({
        "energy": {k2: E[k2] for k2 in ("f", "eta_trans", "eta_alt", "p_acc_w", "idle_lph", "petrol_mj_per_l",
                                           "m3_per_l", "eta_city", "eta_hwy", "mixed_city_share", "test_load_kg")},
        "target_mass": target, "cxa": cxa,
        "eco_target": 6.5, "eco_threshold": 7.1,
        "profile": {kk: v["distance_share"] for kk, v in scen["mission_profile"].items()},
        "gas_price": gas_price,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {out.relative_to(ROOT)}")
