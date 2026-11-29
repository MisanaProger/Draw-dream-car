"""Глава 1.6. Семейство силовых установок: масса, место, цена, энергия, зима, стоимость владения.

Использует модель энергии главы 1.5 (budgets.py) и добавляет к ней электропривод и рекуперацию.
Запуск:  python models/scripts/powertrains.py
Пишет docs/assets/data/powertrains.json для конструктора на сайте.
"""
import importlib.util
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("budgets", ROOT / "models" / "scripts" / "budgets.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

P = yaml.safe_load((ROOT / "models" / "project" / "powertrains.yaml").read_text(encoding="utf-8"))
REQ = {r["id"]: r for r in B.tz["requirements"]}
CXA = REQ["R-AERO-01"]["target"]["value"]
G = 9.81
EN = P["energy"]
W = EN["winter"]
LOAD = B.E["test_load_kg"]
S_CITY = B.E["mixed_city_share"]
ETA_DRIVE, REGEN = 0.85, 0.60        # батарея→колесо; доля тормозной энергии, которую можно вернуть (оценка)


# ---------- энергия ----------
def wheel_parts(m, cxa, f, rho):
    city = (0.5 * m * sum((v / 3.6) ** 2 for v in (15, 32, 50)), m * G * f * 1000, 0.5 * rho * cxa * 7.5**2 * 1000)
    vs = 25.0
    hwy = (m * G * f * 1000, 0.5 * rho * cxa * vs**2 * 1000)
    return city, hwy


def ev_kwh(m, cxa, winter=False, heat_kw=0.0):
    """кВт·ч из батареи на 100 км, смешанный цикл."""
    rho = W["rho"] if winter else 1.2
    f = B.E["f"] * (W["f_factor"] if winter else 1)
    (ek, er, ea), (hr, ha) = wheel_parts(m, cxa, f, rho)
    back = REGEN * ETA_DRIVE * ETA_DRIVE          # энергия разгона, вернувшаяся в батарею
    p_aux = B.E["p_acc_w"] + heat_kw * 1000
    city = (ek * (1 - back) + er + ea) / ETA_DRIVE + p_aux * 195
    hwy = (hr + ha) / ETA_DRIVE + p_aux * 40
    return (S_CITY * city + (1 - S_CITY) * hwy) / 3.6e6 * 100


def hev_l(m, cxa):
    """Полный гибрид: рекуперация, мотор в зоне хорошего КПД, без холостого хода (оценка КПД 30/29 %)."""
    (ek, er, ea), (hr, ha) = wheel_parts(m, cxa, B.E["f"], 1.2)
    back = REGEN * ETA_DRIVE * ETA_DRIVE
    city = ((ek * (1 - back) + er + ea) / 0.9 + B.E["p_acc_w"] * 195 / 0.5) / 0.30
    hwy = ((hr + ha) / 0.9 + B.E["p_acc_w"] * 40 / 0.5) / 0.29
    return (S_CITY * city + (1 - S_CITY) * hwy) / (B.E["petrol_mj_per_l"] * 1e6) * 100


def variant(key):
    v = P["variants"][key]
    mods = [P["modules"][k] for k in v["modules"]]
    mass = P["glider_kg"] + P["reserve_kg"] + sum(m["kg"] for m in mods)
    usd = sum(m["usd"] for m in mods)
    bat_kg = bat_l = 0.0
    kwh = 0.0
    if "battery" in v:
        bt = P["batteries"][v["battery"]["type"]]
        kwh = v["battery"]["kwh"]
        bat_kg = kwh * 1000 / bt["wh_per_kg"]
        bat_l = kwh * 1000 / bt["wh_per_l"]
        usd += kwh * bt["usd_per_kwh"]
        mass += bat_kg
    if key in ("bifuel", "mild"):
        bat_l = P["bay_litres"]                     # баллоны занимают отсек целиком
    return v, mass, usd, kwh, bat_kg, bat_l


def energy(key, mass, kwh):
    """Возвращает: стоимость 100 км (тыс. сум) летом, расход летом и зимой (строкой), запас на электричестве лето/зима."""
    pr = EN["prices_uzs"]
    p_kwh = EN["home_share"] * pr["kwh_home"] + (1 - EN["home_share"]) * pr["kwh_station"]
    grid = 1 + EN["charge_loss"]
    m = mass + LOAD
    kind = P["variants"][key]["energy"]
    petrol = B.mixed(m, CXA)
    out = {"ev_km": None, "ev_km_winter": None, "q": {"petrol_l": 0.0, "cng_m3": 0.0, "kwh": 0.0}}
    if kind == "petrol":
        out["q"]["petrol_l"] = petrol
        out.update(cost=petrol * pr["petrol_l"], summer=f"{petrol:.1f} л", winter=f"{petrol * (1 + W['ice_penalty']):.1f} л")
    elif kind in ("cng", "cng_mild"):
        q = petrol * B.E["m3_per_l"] * (1 - EN["mild_saving"] if kind == "cng_mild" else 1)
        out["q"].update(cng_m3=0.95 * q, petrol_l=0.05 * q / B.E["m3_per_l"])
        out.update(cost=0.95 * q * pr["cng_m3"] + 0.05 * q / B.E["m3_per_l"] * pr["petrol_l"],
                   summer=f"{q:.1f} м³", winter=f"{q * (1 + W['ice_penalty']):.1f} м³")
    elif kind == "hev":
        q = hev_l(m, CXA)
        out["q"]["petrol_l"] = q
        out.update(cost=q * pr["petrol_l"], summer=f"{q:.1f} л", winter=f"{q * (1 + W['ice_penalty']):.1f} л")
    else:
        heat = W["heat_kw_hp"] if kind == "bev" else W["heat_kw_ptc"]
        e_s, e_w = ev_kwh(m, CXA), ev_kwh(m, CXA, winter=True, heat_kw=heat)
        usable = 0.9 * kwh
        out["ev_km"], out["ev_km_winter"] = usable / e_s * 100, usable / e_w * 100
        if kind == "bev":
            out["q"]["kwh"] = e_s * grid
            out.update(cost=e_s * grid * p_kwh, summer=f"{e_s * grid:.1f} кВт·ч", winter=f"{e_w * grid:.1f} кВт·ч")
        else:
            uf = EN["phev_uf"] if kind == "phev" else EN["erev_uf"]
            q = hev_l(m, CXA) * (1.0 if kind == "phev" else 1.1)   # EREV на трассе теряет на двойном преобразовании
            out["q"].update(kwh=uf * e_s * grid, petrol_l=(1 - uf) * q)
            out.update(cost=uf * e_s * grid * p_kwh + (1 - uf) * q * pr["petrol_l"],
                       summer=f"{uf * e_s * grid:.1f} кВт·ч + {(1 - uf) * q:.1f} л",
                       winter=f"{uf * e_w * grid:.1f} кВт·ч + {(1 - uf) * q * (1 + W['ice_penalty']):.1f} л")
    return out


if __name__ == "__main__":
    n = lambda x: f"{x:,.0f}".replace(",", " ")
    rows = {}
    base_usd = variant("petrol")[2]
    for key in P["variants"]:
        v, mass, usd, kwh, bat_kg, bat_l = variant(key)
        e = energy(key, mass, kwh)
        prem_rub = (usd - base_usd) * P["usd_rub"] * P["price_chain"] / 1e6       # млн ₽ в рознице
        prem_pct = prem_rub / P["base_price_rub_mln"] * 100
        energy5 = e["cost"] * EN["km_5y"] / 100 / 1e6                             # млн сум за 5 лет
        tco = prem_pct + energy5 / EN["base_price_uzs_mln"] * 100
        bt = P["batteries"][v["battery"]["type"]] if "battery" in v else None
        rows[key] = dict(text=v["text"], mass=mass, kwh=kwh, bat_kg=bat_kg, bat_l=bat_l, q=e["q"],
                         bat_usd_kwh=bt["usd_per_kwh"] if bt else 0, other_usd=usd - (kwh * bt["usd_per_kwh"] if bt else 0) - base_usd,
                         prem_rub=prem_rub, prem_pct=prem_pct, cost100=e["cost"] / 1000, energy5=energy5,
                         tco=tco, summer=e["summer"], winter=e["winter"], ev_km=e["ev_km"], ev_km_w=e["ev_km_winter"])

    print(f"{'вариант':<34}{'масса':>6}{'кВт·ч':>6}{'объём':>6}{'доплата':>9}{'100 км':>8}{'5 лет':>7}  {'расход летом / зимой':<46}{'на электр., км'}")
    print(f"{'':<34}{'кг':>6}{'':>6}{'л':>6}{'% цены':>9}{'т. сум':>8}{'% цены':>7}")
    for k, r in rows.items():
        ev = f"{r['ev_km']:.0f} / {r['ev_km_w']:.0f}" if r["ev_km"] else "—"
        vol = f"{r['bat_l']:.0f}" if r["bat_l"] else "—"
        print(f"{r['text']:<34}{r['mass']:>6.0f}{(r['kwh'] or 0):>6.1f}{vol:>6}{r['prem_pct']:>+8.0f}%{r['cost100']:>8.1f}{r['tco']:>6.0f}%  "
              f"{r['summer'] + ' / ' + r['winter']:<46}{ev}")

    print("\nЧувствительность к цене батареи (стоимость владения за 5 лет, % цены):")
    for mult in (1.0, 1.5, 2.0):
        line = []
        for k in ("bifuel", "phev", "erev", "bev40", "bev60"):
            r = rows[k]
            extra = r["kwh"] * r["bat_usd_kwh"] * (mult - 1) * P["usd_rub"] * P["price_chain"] / 1e6 / P["base_price_rub_mln"] * 100
            line.append(f"{r['text'].split(' (')[0][:22]} {r['tco'] + extra:.0f}%")
        print(f"  цена батарей ×{mult}: " + "; ".join(line))

    # Налог платформы: шасси считаем по полной массе самого тяжёлого варианта семейства
    gvw = lambda m: m + P["payload_kg"]
    base = rows["bifuel"]["mass"]
    chassis = B.b["mass"]["shares"]["chassis"]["share"]
    print("\nНалог общей платформы: шасси рассчитано на самый тяжёлый вариант (шасси ∝ полной массе, оценка)")
    chassis_kg = 267
    for heaviest in ("bifuel", "phev", "erev", "bev40", "bev60"):
        hm = rows[heaviest]["mass"]
        tax = chassis_kg * (gvw(hm) / gvw(base) - 1)
        print(f"  до «{rows[heaviest]['text']}» ({hm:.0f} кг): шасси {tax:+.0f} кг для всех вариантов")

    print(f"\nЭнергетический отсек под полом: {P['bay_litres']} л — в него помещается батарея "
          f"до {P['bay_litres'] * P['batteries']['ev']['wh_per_l'] / 1000:.0f} кВт·ч (LFP, {P['batteries']['ev']['wh_per_l']} Вт·ч/л)")

    # Проверка модели электромобиля: потеря запаса хода зимой
    m = rows["bev40"]["mass"] + LOAD
    s = ev_kwh(m, CXA)
    for label, heat in (("тепловой насос, 2,5 кВт", 2.5), ("ТЭН, 4 кВт", 4.0)):
        w = ev_kwh(m, CXA, winter=True, heat_kw=heat)
        print(f"  электромобиль при −20 °C, {label}: {w:.1f} против {s:.1f} кВт·ч/100 км → запас хода −{(1 - s / w) * 100:.0f} %")
    pm = B.mixed(rows["petrol"]["mass"] + LOAD, CXA)
    hm_ = hev_l(rows["hev"]["mass"] + LOAD, CXA)
    print(f"  полный гибрид против бензина: {hm_:.2f} против {pm:.2f} л → −{(1 - hm_ / pm) * 100:.0f} % (Camry: −38 % по EPA)")

    out = ROOT / "docs" / "assets" / "data" / "powertrains.json"
    def rnd(x):
        if isinstance(x, float):
            return round(x, 3)
        if isinstance(x, dict):
            return {a: rnd(b2) for a, b2 in x.items()}
        return x
    out.write_text(json.dumps({"variants": {k: rnd(r) for k, r in rows.items()},
                               "consts": {"usd_rub": P["usd_rub"], "price_chain": P["price_chain"],
                                          "base_price_rub_mln": P["base_price_rub_mln"], "prices": EN["prices_uzs"],
                                          "home_share": EN["home_share"], "base_price_uzs_mln": EN["base_price_uzs_mln"],
                                          "km_5y": EN["km_5y"], "bay_litres": P["bay_litres"]}},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {out.relative_to(ROOT)}")
