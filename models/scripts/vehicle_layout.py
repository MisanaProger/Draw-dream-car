"""Глава 2.2. Компоновка: из посадки людей и семейства силовых установок — база, свесы, колея,
зоны под полом, размещение баллонов и батареи, багажник, развесовка, проходимость.

1. Шина и колесо.
2. База: цепочка по длине от передней оси до задней.
3. Свесы: передний — стопка «мотор, охлаждение, удар», задний — остаток длины.
4. Ширина: колея, отсек и пороги, место между колёсами под поперечный агрегат, разворот.
5. Зоны под полом: ровная Z1, глубокая Z2 под задним сиденьем, ниша Z3 под полом багажника.
6. Размещение по вариантам семейства: баллоны метана, бензобак, батарея.
7. Развесовка по осям и нагрузка на шины.
8. Проходимость: углы въезда, съезда и рампы.
9. Эталон 2101.

Запуск:  python models/scripts/vehicle_layout.py
Пишет docs/assets/data/layout.json для виджета «Компоновка в разрезе».
"""
import importlib.util
import itertools
import json
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "models" / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


OP = load("occupant_package")
LY = yaml.safe_load((ROOT / "models" / "project" / "layout.yaml").read_text(encoding="utf-8"))
PT = yaml.safe_load((ROOT / "models" / "project" / "powertrains.yaml").read_text(encoding="utf-8"))
REQ = OP.REQ
TY, BD, XC, FO, YC, ZN, CNG, PE, TR, MS, GR, R1 = (LY[k] for k in (
    "tyre", "body", "x_chain", "front_overhang", "y_chain", "zones", "cng", "petrol", "trunk", "mass",
    "ground", "reference_2101"))
rad, deg = math.radians, math.degrees
G = 9.81


# ---------- 1. Шина ----------
D = TY["rim_in"] * 25.4 + 2 * TY["width"] * TY["aspect"]
RT = D / 2


# ---------- 2. База ----------
RAISE = round(OP.bay_raise(OP.PK["bay"]["footprints"]["full_floor"]["area_m2"])[1])   # 61 мм, гл. 2.1
PKG = OP.package(RAISE)
x_toe = RT + XC["wheelhouse_gap"] + XC["wheelhouse_sheet"]
x_heel = x_toe + XC["toe_to_heel"]
m95 = OP.PEOPLE["m95"][1]
reach95 = OP.leg_reach(m95, PKG["h30_f"], OP.PO["knee_large_deg"])
h_ref = XC["driver_ref_cm"] * 10
knee_ref = (OP.PO["knee_small_deg"] + OP.PO["knee_large_deg"]) / 2 + 7      # как в гл. 2.1
x_front_h = x_heel + OP.leg_reach(h_ref, PKG["h30_f"], knee_ref)            # водитель 185 см
x_front_h95 = x_heel + reach95                                              # крайнее заднее: мужчина 95 %
x_rear_h = x_front_h + XC["couple"]
WB_RAW = x_rear_h + XC["rear_h_to_axle"]
WB = math.ceil((WB_RAW + XC["z2_extra"]) / 10) * 10      # решение: запас под второй баллон в Z2 (см. раздел 6)


# ---------- 3. Свесы ----------
LF = FO["engine_ahead"] + FO["engine_gap"] + FO["cooling"] + FO["crash_box"] + FO["bumper"]
LR = BD["length"] - WB - LF
crush = FO["engine_gap"] + FO["cooling"] + FO["crash_box"] + FO["bumper"] + FO["engine_to_dash"]
v_crash = FO["crash_kmh"] / 3.6
need_crush = v_crash ** 2 / (2 * FO["crash_g"] * G) * 1000
g_avail = v_crash ** 2 / (2 * crush / 1000) / G


# ---------- 4. Ширина ----------
TRACK = round((BD["width"] - (YC["vesta"]["width"] - YC["vesta"]["track"])) / 2) * 2
BAY_W = BD["width"] - 2 * YC["sill_zone"]
Z2_W = TRACK - 2 * YC["rear_arm_zone"]
SHOULDER = BD["width"] - 2 * YC["door"]
di = rad(YC["steer_inner_deg"])
sweep = TY["width"] / 2 * math.cos(di) + RT * math.sin(di)        # насколько внутрь заходит повёрнутое колесо
bay_clear = TRACK - 2 * (sweep + YC["arch_gap"] + YC["rail"])
do = math.atan(1 / (1 / math.tan(di) + TRACK / WB))                 # Аккерман
R_out = WB / math.sin(do) / 1000
turn_d = 2 * R_out


# ---------- 5. Зоны под полом ----------
SH = ZN["shell"]
z_bay_bottom = GR["clearance"]
Z1 = {"x0": ZN["z1_start"], "x1": x_rear_h - ZN["z2_ahead_of_rear_h"], "w": BAY_W,
      "h": RAISE + OP.PK["free_gap"]}
Z2 = {"x0": Z1["x1"], "x1": WB - ZN["z2_behind_axle_gap"], "w": Z2_W,
      "h": PKG["zr"] - ZN["seat_pan"] - ZN["seat_pan_gap"] - z_bay_bottom}
for z in (Z1, Z2):
    z["len"] = z["x1"] - z["x0"]
    z["hi"] = z["h"] - SH                                   # внутренняя высота
    z["vol"] = z["len"] * z["w"] * z["hi"] / 1e6            # л
Z1["vol_ice"] = Z1["len"] * (Z1["w"] - ZN["tunnel_width"]) * Z1["hi"] / 1e6
Z3 = {"x0": WB + 250, "x1": WB + 250 + ZN["z3_length"], "w": ZN["z3_width"],
      "z_floor": ZN["z3_floor_z"], "depth": ZN["z3_well_depth"]}


def cyl_volume(od, length):
    """Водяной объём баллона с полусферическими днищами, л."""
    di_ = od - 2 * CNG["wall"]
    body = max(length - CNG["valve"] - di_, 0)
    return (math.pi / 4 * di_ ** 2 * body + math.pi / 6 * di_ ** 3) / 1e6


def z2_cylinders(od):
    gap = CNG["mount_gap"]
    if od + 2 * gap > Z2["hi"] + SH:      # защита снизу входит в зазор
        return 0, 0
    n = int((Z2["len"] - gap) // (od + gap))
    length = Z2["w"] - ZN["exhaust_corridor"] - 2 * gap
    return n, length


def z3_cylinder(od):
    gap = CNG["mount_gap"]
    length = Z3["w"] - 2 * gap
    raise_floor = max(od + 2 * gap - Z3["depth"], 0)
    return length, raise_floor


def cng_options():
    """Перебор: 0…n баллонов одного диаметра в Z2 и 0…n баллонов одного диаметра в нише Z3."""
    rows = []
    gap = CNG["mount_gap"]
    for od2, od3 in itertools.product(CNG["od_mm"], CNG["od_mm"]):
        n2_max, l2 = z2_cylinders(od2)
        l3, rf3 = z3_cylinder(od3)
        n3_max = int((Z3["x1"] - Z3["x0"] - gap) // (od3 + gap))
        for n2, n3 in itertools.product(range(n2_max + 1), range(n3_max + 1)):
            if n2 + n3 == 0:
                continue
            v2 = n2 * cyl_volume(od2, l2)
            v3 = n3 * cyl_volume(od3, l3)
            v = v2 + v3
            if v < CNG["need_l"]:
                continue
            rf = rf3 if n3 else 0
            l3_used = l3
            if n3 and v > CNG["need_l"]:          # укорачиваем баллоны ниши до нужного объёма: меньше массы
                di_ = od3 - 2 * CNG["wall"]
                cut = (v - CNG["need_l"]) / n3 * 1e6 / (math.pi / 4 * di_ ** 2)
                cut = min(cut, l3 - CNG["valve"] - di_)
                l3_used = l3 - cut
                v3 = n3 * cyl_volume(od3, l3_used)
                v = v2 + v3
            rows.append({"od2": od2 if n2 else None, "n2": n2, "l2": l2, "v2": v2,
                         "od3": od3 if n3 else None, "n3": n3, "l3": l3_used, "v3": v3, "raise3": rf,
                         "v": v, "trunk": TR["base_l"] - TR_AREA * rf, "spare": n3 == 0,
                         "kg": v * CNG["kg_per_l"], "n": n2 + n3})
    # лучший — больше багажник, потом запаска, потом меньше баллонов и меньше массы
    rows.sort(key=lambda r: (-round(r["trunk"]), not r["spare"], r["n"], r["kg"]))
    return rows


TR_AREA = ZN["trunk_floor_area_m2"]                             # м² × мм подъёма = л


# ---------- 6. Варианты семейства ----------
def battery_fill(kwh, wh_per_l, z1_first=True, z1_cap=None, z2_cap=None):
    need = kwh * 1000 / wh_per_l
    c1 = Z1["vol"] if z1_cap is None else z1_cap
    c2 = Z2["vol"] if z2_cap is None else z2_cap
    v1 = min(need, c1)
    v2 = min(need - v1, c2)
    return need, v1, v2, need - v1 - v2 <= 1e-6


def x_mid(z):
    return (z["x0"] + z["x1"]) / 2


def variants(best):
    mods = PT["modules"]
    bat = PT["batteries"]["ev"]
    out = {}
    # бифьюэл: баллоны в Z2 (+Z3), бензобак плоский в Z1
    cyl_kg = best["v"] * CNG["kg_per_l"]
    hw_kg = mods["cng_light"]["kg"] - CNG["need_l"] * CNG["kg_per_l"]
    x_cyl = (best["v2"] * x_mid(Z2) + best["v3"] * x_mid(Z3)) / best["v"]   # масса баллона ∝ объёму
    tank_l = PE["bifuel_l"] / PE["fill"]
    out["bifuel"] = {
        "text": PT["variants"]["bifuel"]["text"],
        "items": [("ice", mods["ice"]["kg"], MS["x_modules"]["ice"]), ("mt", mods["mt"]["kg"], MS["x_modules"]["mt"]),
                  ("fuel", mods["fuel_full"]["kg"], x_mid(Z1)), ("cyl", cyl_kg, x_cyl),
                  ("cng_hw", hw_kg, MS["x_modules"]["cng_hw"])],
        "z1": f"бензобак {PE['bifuel_l']} л ({tank_l:.0f} л габарита из {Z1['vol_ice']:.0f})",
        "z2": (f"{best['n2']} × баллон Ø{best['od2']} × {best['l2']:.0f} мм, {best['v2']:.0f} л" if best["n2"] else "—"),
        "z3": (f"{best['n3']} × баллон Ø{best['od3']} × {best['l3']:.0f} мм, {best['v3']:.0f} л" if best["n3"] else "запаска"),
        "trunk": best["trunk"], "spare": best["spare"], "cng_l": best["v"],
    }
    # электромобили
    for key in ("bev40", "bev60"):
        kwh = PT["variants"][key]["battery"]["kwh"]
        need, v1, v2, ok = battery_fill(kwh, bat["wh_per_l"])
        x_b = (v1 * x_mid(Z1) + v2 * x_mid(Z2)) / max(need, 1)
        kg_b = kwh * 1000 / bat["wh_per_kg"]
        out[key] = {
            "text": PT["variants"][key]["text"],
            "items": [("eaxle", mods["eaxle"]["kg"], MS["x_modules"]["eaxle"]),
                      ("hv_misc", mods["hv_misc"]["kg"], MS["x_modules"]["hv_misc"]),
                      ("heat_pump", mods["heat_pump"]["kg"], MS["x_modules"]["heat_pump"]),
                      ("fluids", mods["fluids_ev"]["kg"], MS["x_modules"]["fluids"]),
                      ("battery", kg_b, x_b)],
            "z1": f"батарея {v1:.0f} л", "z2": f"батарея {v2:.0f} л" if v2 > 0.5 else "свободно",
            "z3": "запаска", "trunk": TR["base_l"], "spare": True, "fits": ok, "need_l": need, "v1": v1, "v2": v2,
        }
    # EREV: батарея 38 кВт·ч в Z1 и Z2, бензобак 30 л в остатке Z2
    kwh = PT["variants"]["erev"]["battery"]["kwh"]
    tank = PE["erev_l"] / PE["fill"]
    need, v1, v2, ok = battery_fill(kwh, bat["wh_per_l"], z1_cap=Z1["vol_ice"], z2_cap=Z2["vol"] - tank)
    x_b = (v1 * x_mid(Z1) + v2 * x_mid(Z2)) / need
    out["erev"] = {
        "text": PT["variants"]["erev"]["text"],
        "items": [("ice_gen", mods["ice_gen"]["kg"], MS["x_modules"]["ice_gen"]),
                  ("generator", mods["generator"]["kg"], MS["x_modules"]["generator"]),
                  ("eaxle", mods["eaxle"]["kg"], MS["x_modules"]["eaxle"]),
                  ("hv_misc", mods["hv_misc"]["kg"], MS["x_modules"]["hv_misc"]),
                  ("fuel", mods["fuel_small"]["kg"], x_mid(Z2)),
                  ("battery", kwh * 1000 / bat["wh_per_kg"], x_b)],
        "z1": f"батарея {v1:.0f} л (туннель под выпуск)", "z2": f"батарея {v2:.0f} л + бензобак {PE['erev_l']} л",
        "z3": "запаска", "trunk": TR["base_l"], "spare": True, "fits": ok, "need_l": need, "v1": v1, "v2": v2,
    }
    return out


# ---------- 7. Развесовка ----------
def glider_x():
    """Центр масс «глайдера» подбираем так, чтобы бензиновая версия имела petrol_front_share на передней оси."""
    mods = PT["modules"]
    items = [(mods["ice"]["kg"], MS["x_modules"]["ice"]), (mods["mt"]["kg"], MS["x_modules"]["mt"]),
             (mods["fuel_full"]["kg"], x_mid(Z2))]
    m_g = PT["glider_kg"] + PT["reserve_kg"]
    m_tot = m_g + sum(m for m, _ in items)
    x_cg = (1 - MS["petrol_front_share"]) * WB
    return (m_tot * x_cg - sum(m * x for m, x in items)) / m_g, m_tot


XG, M_PETROL = glider_x()


def axle_loads(items):
    m_g = PT["glider_kg"] + PT["reserve_kg"]
    m = m_g + sum(i[1] for i in items)
    mx = m_g * XG + sum(i[1] * i[2] for i in items)
    p = MS["people_kg"]
    full = [(2 * p, x_front_h), (3 * p, x_rear_h), (MS["luggage_kg"], WB + 500)]
    mf = m + sum(a for a, _ in full)
    mxf = mx + sum(a * b for a, b in full)
    curb = {"m": m, "x": mx / m, "front": 1 - mx / m / WB}
    lad = {"m": mf, "x": mxf / mf, "front": 1 - mxf / mf / WB}
    lad["front_kg"] = lad["front"] * mf
    lad["rear_kg"] = mf - lad["front_kg"]
    return curb, lad


# ---------- 8. Проходимость ----------
def tangent_angle(over, z_lip, r=RT):
    """Угол въезда (съезда): прямая через кромку бампера (свес over, высота z_lip), касательная к колесу снизу.
    Прямая z = z_lip − t·(over − u), u — от оси колеса наружу. Касание: (r − z_lip + over·t) / √(1 + t²) = r."""
    lo, hi = 0.0, 3.0
    for _ in range(80):
        t = (lo + hi) / 2
        if (r - z_lip + over * t) / math.sqrt(1 + t * t) < r:
            lo = t
        else:
            hi = t
    return deg(math.atan(hi))


def turn_diameter(inner_deg, wb=None, track=None):
    wb, track = wb or WB, track or TRACK
    o = math.atan(1 / (1 / math.tan(rad(inner_deg)) + track / wb))
    return 2 * wb / math.sin(o) / 1000


def breakover(h, wb):
    return deg(2 * math.atan(2 * h / wb))


if __name__ == "__main__":
    print("=== 1. Шина ===")
    print(f"  {TY['size']}: диаметр {D:.0f} мм, радиус {RT:.0f} мм; индекс нагрузки {TY['load_index']} — {TY['load_kg']} кг на шину")

    print("\n=== 2. База: цепочка по длине от передней оси ===")
    print(f"  щит передка (за аркой)               x = {x_toe:5.0f}   радиус {RT:.0f} + зазор {XC['wheelhouse_gap']} + арка {XC['wheelhouse_sheet']}")
    print(f"  пятка водителя                       x = {x_heel:5.0f}   + {XC['toe_to_heel']} на стопу и педаль")
    print(f"  точка H водителя 185 см              x = {x_front_h:5.0f}   (мужчина 95 % — {x_front_h95:.0f}; H30 = {PKG['h30_f']:.0f})")
    print(f"  точка H заднего ряда                 x = {x_rear_h:5.0f}   + {XC['couple']} (R-ERG-03)")
    print(f"  задняя ось                           x = {WB_RAW:5.0f}   + {XC['rear_h_to_axle']}  → минимум {WB_RAW:.0f};"
          f" с запасом {XC['z2_extra']} мм под второй баллон — база {WB} мм")
    bm = XC["benchmarks"]
    print("  бенчмарк: " + ", ".join(f"{k} {v}" for k, v in bm.items()))

    print("\n=== 3. Свесы и длина ===")
    print(f"  передний свес: мотор впереди оси {FO['engine_ahead']} + зазор {FO['engine_gap']} + охлаждение {FO['cooling']}"
          f" + краш-боксы {FO['crash_box']} + бампер {FO['bumper']} = {LF} мм")
    print(f"  задний свес: {BD['length']} − {WB} − {LF} = {LR} мм; свесы {LF + LR} мм, база / длина = {WB / BD['length']:.3f}")
    print(f"  лобовой удар {FO['crash_kmh']} км/ч: при {FO['crash_g']} g нужно {need_crush:.0f} мм хода; есть {crush} мм"
          f" (перед мотором {crush - FO['engine_to_dash']} + мотор до щита {FO['engine_to_dash']}) → среднее {g_avail:.1f} g")

    print("\n=== 4. Ширина, колея, разворот ===")
    print(f"  колея: ширина {BD['width']} − (Vesta {YC['vesta']['width']} − {YC['vesta']['track']}) = {TRACK} мм")
    print(f"  отсек: {BD['width']} − 2 × {YC['sill_zone']} (пороги и зона бокового удара) = {BAY_W} мм — в гл. 2.1 брали 1250")
    print(f"  у задней оси между рычагами балки: {TRACK} − 2 × {YC['rear_arm_zone']} = {Z2_W} мм")
    print(f"  ширина в плечах (оценка): {BD['width']} − 2 × {YC['door']} = {SHOULDER} мм")
    print(f"  колесо, повёрнутое на {YC['steer_inner_deg']}°, заходит внутрь на {sweep:.0f} мм от центра;"
          f" между лонжеронами остаётся {bay_clear:.0f} мм — бюджет длины поперечного агрегата (гл. 5.1)")
    print(f"  Аккерман: внутреннее {YC['steer_inner_deg']}°, наружное {deg(do):.1f}° → радиус по колее наружного колеса"
          f" {R_out:.2f} м, диаметр разворота {turn_d:.1f} м")
    print("  диаметр разворота от угла внутреннего колеса: " +
          ", ".join(f"{a}° — {turn_diameter(a):.1f} м" for a in (36, 38, 40, 42)))

    print("\n=== 5. Зоны под полом ===")
    for name, z in (("Z1 ровная под ногами", Z1), ("Z2 под задним сиденьем", Z2)):
        print(f"  {name:<24} x {z['x0']:.0f}…{z['x1']:.0f} ({z['len']:.0f} мм) × {z['w']} × {z['h']:.0f} мм"
              f" (внутри {z['hi']:.0f}) → {z['vol']:.0f} л")
    print(f"  Z1 у версий с ДВС (минус туннель {ZN['tunnel_width']} мм): {Z1['vol_ice']:.0f} л")
    total = Z1["vol"] + Z2["vol"]
    print(f"  всего Z1 + Z2: {total:.0f} л — в гл. 1.6 закладывали 160 л; батарея LFP до"
          f" {total * PT['batteries']['ev']['wh_per_l'] / 1000:.0f} кВт·ч")
    print(f"  площадь Z1: {Z1['len'] * Z1['w'] / 1e6:.2f} м² (гл. 2.1 закладывала 2,10 м² на все 160 л)")
    cell = ZN["cell_min_height"]
    min_raise = cell + SH - OP.PK["free_gap"]
    kwh40 = PT["variants"]["bev40"]["battery"]["kwh"] * 1000 / PT["batteries"]["ev"]["wh_per_l"]
    print(f"  тоньше {cell} мм внутри модуль не сделать → Z1 имеет смысл только при подъёме пола ≥ {min_raise} мм"
          f" (R-PKG-01 — 60); без Z1 остаётся Z2: {Z2['vol']:.0f} л = {Z2['vol'] * 0.25:.0f} кВт·ч < 40")
    dz2 = (kwh40 - Z2["vol"]) * 1e6 / (Z2["w"] * Z2["hi"])
    print(f"  чтобы 40 кВт·ч ({kwh40:.0f} л) легли в одну Z2 без подъёма пола, её надо удлинить на {dz2:.0f} мм → база {WB + dz2:.0f}")
    print(f"  Z3 ниша под полом багажника: x {Z3['x0']:.0f}…{Z3['x1']:.0f}, ширина {Z3['w']}, глубина {Z3['depth']} мм")

    print("\n=== 6. Баллоны метана: варианты размещения (нужно ≥ 102 л) ===")
    opts = cng_options()
    print(f"  {'Z2 (под сиденьем)':<26}{'Z3 (ниша)':<20}{'объём':>7}{'масса':>7}{'багажник':>10}  запаска")
    seen = set()
    shown = []
    for r in opts:
        key = (r["od2"], r["n2"], r["od3"], r["n3"])
        if key in seen:
            continue
        seen.add(key)
        shown.append(r)
    for r in shown[:8]:
        z3 = f"{r['n3']} × Ø{r['od3']} × {r['l3']:.0f}, {r['v3']:.0f} л" if r["n3"] else "—"
        z2 = f"{r['n2']} × Ø{r['od2']} × {r['l2']:.0f}, {r['v2']:.0f} л" if r["n2"] else "—"
        print(f"  {z2:<26}{z3:<20}{r['v']:>6.0f}л{r['kg']:>6.0f}кг"
              f"{r['trunk']:>9.0f} л  {'да' if r['spare'] else 'нет'}")
    best = shown[0]
    L0 = Z2["len"]
    sens = []
    for d in (-30, -20, -10, 0):
        Z2["len"] = L0 + d
        o = cng_options()[0]
        sens.append(f"{WB + d}: {o['n2']}+{o['n3']} баллона, багажник {o['trunk']:.0f} л")
    Z2["len"] = L0
    print("  база и багажник версии с метаном: " + "; ".join(sens))
    vc = TR["vesta_cng"]
    oc = TR["octavia_gtec"]
    print(f"  для сравнения: баллон в багажнике, как у Vesta CNG: {vc['base']} → {vc['with_cng']} л (−{vc['base'] - vc['with_cng']});"
          f" под полом багажника, как у Octavia G-TEC: {oc['base']} → {oc['with_cng']} л (−{oc['base'] - oc['with_cng']})")

    V = variants(best)
    print("\n=== 7. Варианты семейства: что где лежит ===")
    for k, v in V.items():
        fit = "" if v.get("fits", True) else "  НЕ ПОМЕЩАЕТСЯ"
        print(f"  {v['text']:<34} Z1: {v['z1']:<38} Z2: {v['z2']:<36} Z3: {v['z3']}{fit}")

    print("\n=== 8. Развесовка (полная масса: + 5 × 75 кг и 75 кг багажа) ===")
    print(f"  центр масс глайдера подобран по бензиновой версии ({MS['petrol_front_share'] * 100:.0f} % спереди):"
          f" x = {XG:.0f} мм от передней оси")
    print(f"  {'вариант':<34}{'снар., кг':>10}{'перед':>8}{'полная':>8}{'перед':>8}{'перед. ось':>11}{'задн. ось':>10}{'на шину':>9}")
    loads = {}
    for k, v in V.items():
        c, l = axle_loads(v["items"])
        tyre = max(l["front_kg"], l["rear_kg"]) / 2
        loads[k] = {"curb": c, "laden": l, "tyre": tyre}
        print(f"  {v['text']:<34}{c['m']:>10.0f}{c['front'] * 100:>7.0f}%{l['m']:>8.0f}{l['front'] * 100:>7.0f}%"
              f"{l['front_kg']:>10.0f}{l['rear_kg']:>10.0f}{tyre:>8.0f}{'' if tyre <= TY['load_kg'] else ' !'}")

    print("\n=== 9. Проходимость ===")
    a_in = tangent_angle(LF, GR["front_lip_z"])
    a_out = tangent_angle(LR, GR["rear_lip_z"])
    bo = breakover(GR["clearance"], WB)
    print(f"  угол въезда {a_in:.1f}° (кромка бампера {GR['front_lip_z']} мм, свес {LF} мм)")
    print(f"  угол съезда {a_out:.1f}° (кромка {GR['rear_lip_z']} мм, свес {LR} мм)")
    print(f"  угол рампы {bo:.1f}° (клиренс {GR['clearance']} мм посередине базы {WB} мм)")

    print("\n=== 10. Эталон 2101 ===")
    do1 = math.asin(R1["wheelbase"] / (R1["turning_radius"] * 1000))
    di1 = math.atan(1 / (1 / math.tan(do1) - R1["track"] / R1["wheelbase"]))
    print(f"  радиус 5,6 м по колее наружного колеса → наружное колесо {deg(do1):.1f}°, внутреннее (Аккерман) {deg(di1):.1f}°")
    R_ours_same = WB / math.sin(do1) / 1000
    print(f"  наша база с углами 2101: радиус {R_ours_same:.2f} м (диаметр {2 * R_ours_same:.1f}); с нашими {YC['steer_inner_deg']}° — {R_out:.2f} м")
    print(f"  угол рампы 2101: {breakover(170, R1['wheelbase']):.1f}° против нашего {bo:.1f}°")
    print(f"  база / длина: 2101 {R1['wheelbase'] / R1['length']:.3f}, наша {WB / BD['length']:.3f}")

    out = {
        "D": round(D), "wb": WB, "lf": LF, "lr": LR, "L": BD["length"], "H": BD["height"], "clearance": GR["clearance"],
        "x_toe": round(x_toe), "x_heel": round(x_heel), "x_front_h": round(x_front_h), "x_rear_h": round(x_rear_h),
        "zf": round(PKG["zf"]), "zr": round(PKG["zr"]), "heel_z": round(PKG["heel"]), "raise": RAISE,
        "z1": {k: round(v, 1) for k, v in Z1.items()}, "z2": {k: round(v, 1) for k, v in Z2.items()},
        "z3": Z3, "track": TRACK, "turn_d": round(turn_d, 2),
        "angles": {"in": round(a_in, 1), "out": round(a_out, 1), "ramp": round(bo, 1)},
        "lips": {"front": GR["front_lip_z"], "rear": GR["rear_lip_z"]},
        "cng_best": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in best.items()},
        "variants": {k: {"text": v["text"], "z1": v["z1"], "z2": v["z2"], "z3": v["z3"], "trunk": round(v["trunk"]),
                         "spare": v["spare"],
                         "curb": round(loads[k]["curb"]["m"]), "front_curb": round(loads[k]["curb"]["front"], 3),
                         "laden": round(loads[k]["laden"]["m"]), "front_laden": round(loads[k]["laden"]["front"], 3),
                         "x_cg": round(loads[k]["curb"]["x"]), "x_cg_laden": round(loads[k]["laden"]["x"]),
                         "v1": round(v.get("v1", 0)), "v2": round(v.get("v2", 0))}
                     for k, v in V.items()},
    }
    path = ROOT / "docs" / "assets" / "data" / "layout.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
