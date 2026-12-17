"""Глава 3.1. Эскиз и пропорции: силуэт сбоку поверх твёрдых точек.

1. Твёрдые точки из глав 2.1–2.2: колёса, точки H, головы, глаза, мотор.
2. Силуэт из шести параметров: капот, ветровое стекло, крыша, заднее стекло, багажник.
3. Ограничения: головы, обзор (Правила ООН № 125), зазор над мотором, длина крышки багажника.
4. Сколько места даёт наклон стёкол: перебор углов.
5. Пропорции против бенчмарков и 2101.

Запуск:  python models/scripts/sketch.py
Пишет docs/assets/data/sketch.json для виджета «Эскиз поверх компоновки».
"""
import importlib.util
import json
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("vl", ROOT / "models" / "scripts" / "vehicle_layout.py")
VL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(VL)
OP = VL.OP
SK = yaml.safe_load((ROOT / "models" / "project" / "sketch.yaml").read_text(encoding="utf-8"))
PF, LM, BM = SK["profile"], SK["limits"], SK["benchmarks"]
rad, deg = math.radians, math.degrees

WB, LF, LR, L, H, W = VL.WB, VL.LF, VL.LR, VL.BD["length"], VL.BD["height"], VL.BD["width"]
TAIL = L - LF
V = OP.VIS
M95 = OP.PEOPLE["m95"][1]
PKG = VL.PKG


# ---------- 1. Твёрдые точки ----------
def heads():
    r = LM["head_r_share"] * M95
    out = {}
    for row, hx, hz, torso in (("front", VL.x_front_h95, PKG["zf"], OP.PO["torso_front_deg"]),
                               ("rear", VL.x_rear_h, PKG["zr"], OP.PO["torso_rear_deg"])):
        top = hz + OP.head(M95, torso)
        out[row] = {"x": hx + V["v1"]["x"] + 0.8 * r, "z": top - r, "r": r, "top": top}
    return out


HEADS = heads()
EYE = {"x": VL.x_front_h95 + V["v1"]["x"], "v1": PKG["zf"] + V["v1"]["z"], "v2": PKG["zf"] + V["v2"]["z"]}


def dist_point_line(px, pz, x0, z0, ang):
    """Расстояние от точки до прямой через (x0, z0), поднимающейся назад под углом ang к горизонтали."""
    dx, dz = math.cos(ang), math.sin(ang)
    return abs((px - x0) * dz - (pz - z0) * dx)


# ---------- 2–3. Силуэт и проверки ----------
def build(p=PF):
    a, b = rad(p["windscreen_deg"]), rad(p["backlight_deg"])
    z_roof = H
    z_edge = H - p["roof_drop"]
    hf = HEADS["front"]
    need = hf["r"] + LM["head_clear"]
    # самое заднее положение стекла, при котором до головы водителя ровно need: сдвигаем нижнюю точку (cowl) вперёд
    # прямая стекла: z = z_c + (x − x_c)·tan a; ищем x на высоте z_edge (верхняя кромка) — header
    # расстояние от центра головы до прямой = need, голова позади и ниже стекла
    # x на высоте головы: x_g = hf.x − need / sin a  (проекция по нормали)
    x_at_head = hf["x"] - need / math.sin(a)
    x_header = x_at_head + (z_edge - hf["z"]) / math.tan(a)
    # капот: от передней кромки до точки стекла; высоту стыка (cowl) ищем пересечением с прямой капота,
    # капот проходит над задним верхним углом мотора с зазором
    eb = LM["engine_box"]
    hood_front = (-LF + p.get("hood_front_dx", 50), p["hood_front_z"])
    hood_rear_pt = (eb["x1"], eb["top_z"] + LM["pedestrian_gap"])
    k = (hood_rear_pt[1] - hood_front[1]) / (hood_rear_pt[0] - hood_front[0])
    # пересечение капота z = hf_z + k(x − x0) и стекла z = z_edge + (x − x_header)·tan a
    ta = math.tan(a)
    x_cowl = (z_edge - x_header * ta - hood_front[1] + k * hood_front[0]) / (k - ta)
    z_cowl = hood_front[1] + k * (x_cowl - hood_front[0])
    # заднее стекло: самое переднее положение, при котором до головы заднего пассажира need
    hr = HEADS["rear"]
    x_at_rhead = hr["x"] + need / math.sin(b)
    x_roof_end = x_at_rhead - (z_edge - hr["z"]) / math.tan(b)
    x_deck = x_roof_end + (z_edge - p["deck_z"]) / math.tan(b)
    deck_len = TAIL - 40 - x_deck
    pts = [(-LF, LM.get("lip", 220)), (-LF, p["bumper_z"]), hood_front, (x_cowl, z_cowl), (x_header, z_edge),
           ((x_header + x_roof_end) / 2, z_roof), (x_roof_end, z_edge), (x_deck, p["deck_z"]),
           (TAIL - 40, p["deck_z"] + 10), (TAIL, p["deck_z"] - 80), (TAIL, 300)]
    # проверки
    checks = {}
    z_line_5 = EYE["v2"] - (EYE["x"] - x_cowl) * math.tan(rad(V["datum_down_deg"]))
    checks["vision_down"] = (z_cowl <= z_line_5, f"стык капота и стекла {z_cowl:.0f} мм, луч 5° вниз там на {z_line_5:.0f} мм")
    z_line_7 = EYE["v1"] + (EYE["x"] - x_header) * math.tan(rad(V["datum_up_deg"]))
    checks["vision_up"] = (z_edge - 40 >= z_line_7, f"верх прозрачной части {z_edge - 40:.0f} мм, луч 7° вверх там на {z_line_7:.0f} мм")
    hood_at_front_eng = hood_front[1] + k * (eb["x0"] - hood_front[0])
    gap_f = hood_at_front_eng - eb["top_front_z"]
    checks["pedestrian"] = (gap_f >= LM["pedestrian_gap"] - 0.5,
                            f"капот над мотором: спереди {gap_f:.0f} мм, сзади {LM['pedestrian_gap']} мм (нужно {LM['pedestrian_gap']})")
    checks["deck"] = (deck_len >= LM["deck_min"], f"крышка багажника {deck_len:.0f} мм")
    # эффективный наклон кормы: от конца крыши до кромки багажника
    eff = deg(math.atan((z_edge - (p["deck_z"] + 10)) / (TAIL - 40 - x_roof_end)))
    lo, hi = LM["ahmed"]
    checks["ahmed"] = (not (lo <= eff <= hi), f"наклон кормы от крыши до кромки багажника {eff:.1f}°")
    # багажник
    x_seat = VL.x_rear_h + LM["seatback_behind_h"]
    trunk = (TAIL - 60 - x_seat) * LM["trunk_width"] * (p["deck_z"] - 50 - LM["trunk_floor_z"]) / 1e6 * LM["trunk_fill"]
    # площадь силуэта (шнурование)
    poly = pts + [(WB + VL.RT, 300), (-LF, 220)]
    area = 0.5 * abs(sum(x1 * z2 - x2 * z1 for (x1, z1), (x2, z2) in zip(poly, poly[1:] + poly[:1]))) / 1e6
    glass = 0.5 * (H - p["belt_z"])
    return {"pts": pts, "x_cowl": x_cowl, "z_cowl": z_cowl, "x_header": x_header, "x_roof_end": x_roof_end,
            "x_deck": x_deck, "deck_len": deck_len, "eff": eff, "trunk": trunk, "area": area, "checks": checks,
            "hood_k": k}


def proportions(d):
    out = {"база / длина": d["wb"] / d["L"], "высота / ширина": d["H"] / d["W"]}
    if "D" in d:
        out["колесо / высота"] = d["D"] / d["H"]
    if "lf" in d:
        out["передний свес / база"] = d["lf"] / d["wb"]
    return out


if __name__ == "__main__":
    print("=== 1. Твёрдые точки (мужчина 95 %, сиденье в заднем положении) ===")
    for row, hd in HEADS.items():
        print(f"  голова {'водителя' if row == 'front' else 'заднего пассажира'}: центр x = {hd['x']:.0f}, z = {hd['z']:.0f},"
              f" радиус {hd['r']:.0f}, макушка {hd['top']:.0f} мм")
    print(f"  глаза: x = {EYE['x']:.0f}, V1 = {EYE['v1']:.0f}, V2 = {EYE['v2']:.0f} мм; мотор до x = {LM['engine_box']['x1']},"
          f" верх {LM['engine_box']['top_z']} мм")

    print("\n=== 2. Силуэт выбранного эскиза ===")
    s = build()
    print(f"  ветровое стекло {PF['windscreen_deg']}°: стык с капотом x = {s['x_cowl']:.0f}, z = {s['z_cowl']:.0f};"
          f" верх стекла x = {s['x_header']:.0f}")
    print(f"  от передней оси до стыка капота и стекла: {s['x_cowl']:.0f} мм ({s['x_cowl'] / WB:.2f} базы)")
    print(f"  заднее стекло {PF['backlight_deg']}°: конец крыши x = {s['x_roof_end']:.0f}, кромка багажника x = {s['x_deck']:.0f},"
          f" крышка {s['deck_len']:.0f} мм")
    print(f"  площадь силуэта сбоку {s['area']:.2f} м²; багажник по силуэту ≈ {s['trunk']:.0f} л (гл. 2.2: 433 л)")

    print("\n=== 3. Проверки ===")
    for k, (ok, txt) in s["checks"].items():
        print(f"  [{'да ' if ok else 'НЕТ'}] {k:<12} {txt}")

    print("\n=== 4. Наклон стёкол: сколько места остаётся ===")
    print(f"  {'стекло':>7}{'стык x':>9}{'стык z':>8}{'5° вниз':>9}{'от бампера':>12}{'стекло, м²':>12}")
    rows_ws = []
    for a in range(22, 42, 2):
        p = dict(PF, windscreen_deg=a)
        t = build(p)
        rows_ws.append({"a": a, "x": round(t["x_cowl"]), "z": round(t["z_cowl"]), "ok": t["checks"]["vision_down"][0]})
        glass = math.hypot(t["x_header"] - t["x_cowl"], H - PF["roof_drop"] - t["z_cowl"]) * LM["glass_width"] / 1e6
        rows_ws[-1]["glass"] = round(glass, 2)
        print(f"  {a:>6}°{t['x_cowl']:>9.0f}{t['z_cowl']:>8.0f}{'да' if t['checks']['vision_down'][0] else 'НЕТ':>9}"
              f"{t['x_cowl'] + LF:>12.0f}{glass:>12.2f}")
    print(f"  {'корма':>7}{'конец крыши':>13}{'крышка':>8}{'эфф. наклон':>13}{'багажник':>10}")
    rows_bl = []
    for b in range(16, 46, 3):
        p = dict(PF, backlight_deg=b)
        t = build(p)
        rows_bl.append({"b": b, "deck": round(t["deck_len"]), "eff": round(t["eff"], 1)})
        print(f"  {b:>6}°{t['x_roof_end']:>13.0f}{t['deck_len']:>8.0f}{t['eff']:>12.1f}°{t['trunk']:>9.0f}л"
              f"{'' if t['checks']['deck'][0] else '  фастбэк'}{'  зона кризиса' if not t['checks']['ahmed'][0] else ''}")

    print(f"  {'багажник':>9}{'эфф. наклон':>13}{'багажник':>10}{'крышка':>8}")
    rows_dk = []
    for dz in range(980, 1141, 20):
        t = build(dict(PF, deck_z=dz))
        rows_dk.append({"z": dz, "eff": round(t["eff"], 1), "trunk": round(t["trunk"])})
        print(f"  {dz:>7}мм{t['eff']:>12.1f}°{t['trunk']:>9.0f}л{t['deck_len']:>8.0f}"
              f"{'  зона кризиса' if not t['checks']['ahmed'][0] else ''}")
    eb = LM["engine_box"]
    k_min = (eb["top_z"] - eb["top_front_z"]) / (eb["x1"] - eb["x0"])
    hf_min = eb["top_front_z"] + LM["pedestrian_gap"] - k_min * (eb["x0"] - (-LF + PF.get("hood_front_dx", 50)))
    print(f"  самая низкая передняя кромка капота при зазоре {LM['pedestrian_gap']} мм над всем мотором: {hf_min:.0f} мм")

    print("\n=== 5. Пропорции ===")
    ours = {"L": L, "W": W, "H": H, "wb": WB, "D": round(VL.D), "lf": LF}
    tab = {"наша": proportions(ours)} | {k: proportions(v) for k, v in BM.items()}
    keys = ["база / длина", "высота / ширина", "колесо / высота", "передний свес / база"]
    print(f"  {'':<10}" + "".join(f"{k:>22}" for k in keys))
    for name, pr in tab.items():
        print(f"  {name:<10}" + "".join(f"{pr[k]:>22.3f}" if k in pr else f"{'—':>22}" for k in keys))

    out = {"wb": WB, "lf": LF, "L": L, "H": H, "D": round(VL.D), "tail": TAIL, "heads": HEADS, "eye": EYE,
           "vision": V, "limits": LM, "profile": PF, "zf": round(PKG["zf"]), "zr": round(PKG["zr"]),
           "x_front_h": round(VL.x_front_h95), "x_rear_h": round(VL.x_rear_h), "x_seat": VL.x_rear_h + LM["seatback_behind_h"]}
    path = ROOT / "docs" / "assets" / "data" / "sketch.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
