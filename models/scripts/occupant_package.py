"""Глава 2.1. Человек в центре: от роста людей к высоте крыши, ходу сиденья и CₓA.

1. Антропометрия: рост 5 % женщин … 95 % мужчин и длины сегментов тела.
2. Калибровка «стопки» по высоте на Toyota Corolla (H61 по SAE J1100).
3. Ход сиденья водителя, расстояние между рядами для R-PAS-01.
4. Что делает с людьми и крышей энергетический отсек под полом (гл. 1.6) и сколько это стоит в CₓA и расходе.
5. Обзор по Правилам ООН № 125: стойка A, нижняя кромка стекла.
6. Проверка на эталоне 2101: под каких людей его проектировали.

Запуск:  python models/scripts/occupant_package.py
Пишет docs/assets/data/occupants.json для виджета «Человек в разрезе».
"""
import importlib.util
import json
import math
from pathlib import Path
from statistics import NormalDist

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("budgets", ROOT / "models" / "scripts" / "budgets.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

O = yaml.safe_load((ROOT / "models" / "project" / "occupants.yaml").read_text(encoding="utf-8"))
A, PO, CAL, PK, VIS = (O[k] for k in ("anthropometry", "posture", "calibration", "package", "vision"))
S = A["segments"]
REQ = {r["id"]: r for r in B.tz["requirements"]}
rad, deg = math.radians, math.degrees
Z95 = A["z95"]


# ---------- 1. Люди ----------
def stature(group, z):
    return (A[group]["mean_cm"] + z * A[group]["sd_cm"]) * 10


PEOPLE = {
    "f5":  ("Женщина, 5 %", stature("women", -Z95)),
    "f50": ("Женщина, 50 %", stature("women", 0)),
    "m50": ("Мужчина, 50 %", stature("men", 0)),
    "r185": ("Взрослый 185 см (R-PAS-01)", 1850.0),
    "m95": ("Мужчина, 95 %", stature("men", Z95)),
}


def head(h_mm, torso_deg):
    """Высота макушки над точкой H по вертикали."""
    return S["hpoint_to_head"] * h_mm * math.cos(rad(torso_deg))


def leg_reach(h_mm, h30, knee_deg):
    """Горизонталь от пятки до точки H при заданном угле в колене."""
    t, l, a = S["thigh"] * h_mm, S["lower_leg"] * h_mm, S["ankle"] * h_mm
    d = math.sqrt(t * t + l * l - 2 * t * l * math.cos(rad(knee_deg)))
    dz = h30 - a
    return math.sqrt(max(d * d - dz * dz, 0))


# ---------- 2. Калибровка на Corolla ----------
def calibrate():
    m95 = PEOPLE["m95"][1]
    line_f = (CAL["h61_front"] - CAL["h61_offset"]) * math.cos(rad(8))
    line_r = (CAL["h61_rear"] - CAL["h61_offset"]) * math.cos(rad(8))
    floor = CAL["height"] - CAL["roof_stack"] - line_f - CAL["h30_front"] - CAL["clearance"]
    gap_f = line_f - head(m95, PO["torso_front_deg"])
    gap_r = line_r - head(m95, PO["torso_rear_deg"])
    drop = line_f - (PO["rear_rise"] + line_r)       # насколько обивка над задним пассажиром ниже, чем над передним
    return {"floor": floor, "gap_f": gap_f, "gap_r": gap_r, "drop": drop, "line_f": line_f, "line_r": line_r}


C = calibrate()


# ---------- 3–4. Пакет: высота крыши при подъёме пола ----------
def package(raise_mm, h30_f=None, h30_r=None, person="m95"):
    """Возвращает высоты и CₓA для подъёма пола raise_mm. H30 по умолчанию — поглощают подъём до минимума."""
    if h30_f is None:
        h30_f = max(PO["h30_front"] - raise_mm, PO["h30_front_min"])
    if h30_r is None:
        h30_r = max(PO["h30_rear"] - raise_mm, PO["h30_rear_min"])
    h = PEOPLE[person][1] if isinstance(person, str) else person
    heel = PK["clearance"] + C["floor"] + raise_mm
    zf = heel + h30_f
    heel_r = heel + PO["h30_front"] + PO["rear_rise"] - PO["h30_rear"]   # задний пол чуть ниже переднего
    zr = heel_r + h30_r
    lining_f = zf + head(h, PO["torso_front_deg"]) + C["gap_f"]
    lining_r = zr + head(h, PO["torso_rear_deg"]) + C["gap_r"]
    lining = max(lining_f, lining_r + C["drop"])     # обивка над передним рядом — высшая точка
    roof = lining + CAL["roof_stack"]
    cxa = PK["aero_ref"]["cxa"] * roof / PK["aero_ref"]["height"]
    return {"heel": heel, "zf": zf, "zr": zr, "h30_f": h30_f, "h30_r": h30_r, "roof": roof, "cxa": cxa}


def bay_raise(area_m2):
    t = PK["bay"]["volume_l"] / 1000 / area_m2 * 1000 + PK["bay"]["shell"]
    return t, max(t - PK["free_gap"], 0)


def couple_distance(h_mm):
    """Минимальное расстояние между точками H рядов, чтобы колени не упёрлись в спинку."""
    knee = S["thigh"] * h_mm * math.cos(rad(PO["rear_thigh_deg"])) + PO["knee_radius"]
    return knee + PO["knee_clearance_min"] + PO["seatback_offset"]


def fuel(cxa):
    m = REQ["R-MASS-01"]["target"]["value"]
    return B.mixed(m, cxa) * B.E["m3_per_l"]


if __name__ == "__main__":
    n = lambda x, d=0: f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
    print("=== 1. Люди (Россия, 19 лет, NCD-RisC 2019; СКО — оценка) ===")
    for k, (name, h) in PEOPLE.items():
        print(f"  {name:<30}{h / 10:>6.1f} см  бедро {S['thigh'] * h:>4.0f}  голень {S['lower_leg'] * h:>4.0f}"
              f"  макушка над H {head(h, PO['torso_front_deg']):>4.0f} мм")
    u = A["ussr_1960s_men"]
    h70 = (u["mean_cm"] + Z95 * u["sd_cm"]) * 10
    pct = NormalDist(A["men"]["mean_cm"], A["men"]["sd_cm"]).cdf(h70 / 10)
    print(f"  95 % мужчин 1960-х: {h70 / 10:.1f} см — сегодня это {pct * 100:.0f}-й процентиль;"
          f" выше него {100 - pct * 100:.0f} % мужчин")

    print(f"\n=== 2. Калибровка на {CAL['name']} (H61 {CAL['h61_front']} / {CAL['h61_rear']} мм) ===")
    print(f"  от точки H до обивки по вертикали: спереди {C['line_f']:.0f}, сзади {C['line_r']:.0f} мм")
    print(f"  пол над клиренсом (оценка через H30 = {CAL['h30_front']}): {C['floor']:.0f} мм")
    print(f"  запас над макушкой мужчины 95 %: спереди {C['gap_f']:.0f}, сзади {C['gap_r']:.0f} мм;"
          f" обивка сзади ниже передней на {C['drop']:.0f} мм")

    print("\n=== 3. Ход сиденья и расстояние между рядами ===")
    x_small = leg_reach(PEOPLE["f5"][1], PO["h30_front"], PO["knee_small_deg"])
    x_large = leg_reach(PEOPLE["m95"][1], PO["h30_front"], PO["knee_large_deg"])
    travel = x_large - x_small
    print(f"  от пятки до точки H: женщина 5 % — {x_small:.0f}, мужчина 95 % — {x_large:.0f} мм;"
          f" ход салазок не меньше {travel:.0f} мм (берём {math.ceil((travel + 15) / 10) * 10})")
    x185 = leg_reach(1850, PO["h30_front"], (PO["knee_small_deg"] + PO["knee_large_deg"]) / 2 + 7)
    cd = couple_distance(1850)
    print(f"  R-PAS-01: водитель 185 см — точка H в {x185:.0f} мм от пятки;"
          f" пассажиру 185 см сзади нужно не меньше {cd:.0f} мм между точками H рядов")

    print("\n=== 4. Подъём пола энергетическим отсеком ===")
    for k, fp in PK["bay"]["footprints"].items():
        t, r = bay_raise(fp["area_m2"])
        print(f"  отсек {fp['text']}: толщина {t:.0f} мм → пол выше на {r:.0f} мм")
    base = package(0)
    print(f"  без отсека: крыша {base['roof']:.0f} мм, CₓA {base['cxa']:.3f}, метан {fuel(base['cxa']):.2f} м³/100 км")
    print(f"  {'подъём':>7}{'H30 перед/зад':>16}{'крыша':>8}{'CₓA':>8}{'метан':>8}  что значит")
    thr = REQ["R-AERO-01"]["threshold"]["value"]
    tgt = REQ["R-AERO-01"]["target"]["value"]
    rows = []
    for r in (0, 20, 40, 60, 80, 100, 120):
        p = package(r)
        roof_only = package(r, PO["h30_front"], PO["h30_rear"])
        st = "цель" if p["cxa"] <= tgt + 1e-9 else ("порог" if p["cxa"] <= thr else "НЕТ")
        rows.append({"raise": r, **{k: round(v, 3) for k, v in p.items()}, "roof_only": round(roof_only["roof"]),
                     "cxa_roof_only": round(roof_only["cxa"], 3), "fuel": round(fuel(p["cxa"]), 2), "state": st})
        print(f"  {r:>7}{p['h30_f']:>8.0f}/{p['h30_r']:<7.0f}{p['roof']:>8.0f}{p['cxa']:>8.3f}{fuel(p['cxa']):>8.2f}  {st};"
              f" если всё в крышу — {roof_only['roof']:.0f} мм, CₓA {roof_only['cxa']:.3f}")
    t, rf = bay_raise(PK["bay"]["footprints"]["full_floor"]["area_m2"])
    pb = package(rf)
    print(f"  отсек во весь пол (+{rf:.0f} мм): крыша {pb['roof']:.0f} мм, CₓA {pb['cxa']:.3f},"
          f" расход +{fuel(pb['cxa']) - fuel(base['cxa']):.2f} м³/100 км к варианту без отсека")
    allowed = max((r for r in range(0, 200) if package(r)["cxa"] <= tgt + 1e-9), default=0)
    print(f"  наибольший подъём пола без потери цели R-AERO-01 ({tgt}): {allowed} мм")

    print("\n=== 5. Обзор (Правила ООН № 125) ===")
    eye = pb["zf"] + VIS["v1"]["z"]
    print(f"  глаза (V1) над землёй: {eye:.0f} мм; V2: {pb['zf'] + VIS['v2']['z']:.0f} мм")
    for d in VIS["pillar_distance"]:
        w = VIS["eye_separation"] + d * math.tan(rad(VIS["a_pillar_max_deg"]))
        print(f"  стойка A в {d} мм от глаз: видимая ширина сечения не больше {w:.0f} мм"
              f" (одним глазом было бы {d * math.tan(rad(VIS['a_pillar_max_deg'])):.0f})")
    dc = VIS["cowl_distance"]
    print(f"  нижняя кромка видимой части стекла в {dc} мм впереди глаз — не выше"
          f" {dc * math.tan(rad(VIS['datum_down_deg'])):.0f} мм под V2; луч 5° вниз касается земли"
          f" в {(pb['zf'] + VIS['v2']['z']) / math.tan(rad(VIS['datum_down_deg'])) / 1000:.1f} м")

    print("\n=== 6. Эталон 2101 ===")
    r1 = O["reference_2101"]
    print(f"  2101: высота {r1['height']}, клиренс {r1['clearance']} мм — как у нас ({PK['clearance']}), но крыша на"
          f" {pb['roof'] - r1['height']:.0f} мм ниже нашей")
    p70 = package(0, person=h70)
    print(f"  наша «стопка» (калибровка на Corolla, клиренс 170) для мужчины 95 % 1960-х: крыша {p70['roof']:.0f} мм"
          f" — у 2101 {r1['height']} мм ({(p70['roof'] / r1['height'] - 1) * 100:+.1f} %)")
    dh = head(PEOPLE["m95"][1], PO["torso_front_deg"]) - head(h70, PO["torso_front_deg"])
    dl = (S["thigh"] + S["lower_leg"]) * (PEOPLE["m95"][1] - h70)
    print(f"  мужчина 95 % сегодня против 1960-х: +{(PEOPLE['m95'][1] - h70) / 10:.1f} см роста →"
          f" макушка выше на {dh:.0f} мм, ноги длиннее на {dl:.0f} мм")

    out = {
        "people": {k: {"text": v[0], "h": round(v[1])} for k, v in PEOPLE.items()},
        "seg": S, "posture": PO, "cal": {k: round(v, 1) for k, v in C.items()},
        "clearance": PK["clearance"], "roof_stack": CAL["roof_stack"], "aero_ref": PK["aero_ref"],
        "aero": {"target": tgt, "threshold": thr}, "vision": VIS, "rows": rows,
        "bay_full_raise": round(rf), "allowed_raise": allowed, "h70": round(h70), "roof70": round(p70["roof"]),
    }
    path = ROOT / "docs" / "assets" / "data" / "occupants.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
