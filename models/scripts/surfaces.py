"""Глава 3.2. Поверхности: от силуэта сбоку к объёму кузова.

1. Поперечное сечение у стойки B и завал боковых стёкол: голова, плечи, ширина крыши.
2. Лобовая площадь A и какой Cx нужен для цели CxA (R-AERO-01); калибровка на 2101.
3. Сопряжение капота и ветрового стекла: классы гладкости G0–G3, кривизна.
4. Жёсткость наружной панели от выпуклости (оболочка Рейсснера + пластина), материалы.
5. Объёмная модель кузова лофтом сечений: площади панелей и стёкол, масса, багажник.

Запуск:  python models/scripts/surfaces.py
Пишет docs/assets/data/surfaces.json (виджет) и docs/assets/models/our_body.glb (3D-модель).
"""
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sk", ROOT / "models" / "scripts" / "sketch.py")
SKM = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SKM)
VL = SKM.VL
SF = yaml.safe_load((ROOT / "models" / "project" / "surfaces.yaml").read_text(encoding="utf-8"))
SEC, TR, OC, FR, PL, CR, PN = SF["section"], SF["trim"], SF["occupants"], SF["frontal"], SF["plan"], SF["crowns"], SF["panel"]
rad, deg = math.radians, math.degrees

W, H, L, WB, LF, RT = SKM.W, SKM.H, SKM.L, SKM.WB, SKM.LF, VL.RT
TAIL = SKM.TAIL
PF = SKM.PF
BELT = PF["belt_z"]
S = SKM.build()
HEADS = SKM.HEADS
PKG = VL.PKG
X_B = VL.x_front_h95 + SF["dlo"]["b_x_from_front_h"]


# ---------- 1. Сечение ----------
def section(theta_deg=SEC["tumblehome_deg"], taper=0.0, n=12):
    """Половина сечения: список отрезков (y, z) снизу вверх с меткой обивки. taper — сужение остекления в плане."""
    zb, zs = SEC["z_bottom"], SEC["z_shoulder"]
    half = W / 2
    pts, tags = [], []
    for i in range(n + 1):                      # низ боковины: подворот к порогу
        z = zb + (zs - zb) * i / n
        pts.append((half - SEC["tuck_low"] * ((zs - z) / (zs - zb)) ** 2, z)); tags.append("door")
    for i in range(1, n + 1):                   # от плеча до линии окон
        z = zs + (BELT - zs) * i / n
        pts.append((half - SEC["tuck_up"] * ((z - zs) / (BELT - zs)) ** 2, z)); tags.append("door")
    t = math.tan(rad(theta_deg))
    yb = half - SEC["tuck_up"] - SEC["glass_inset"] - taper
    z_gt = H - SEC["roof_crown"] - SEC["rail_h"]
    pts.append((yb, BELT)); tags.append("glass")
    y_gt = yb - (z_gt - BELT) * t
    pts.append((y_gt, z_gt)); tags.append("glass")
    y_re = y_gt - SEC["rail_h"] * math.tan(rad(min(theta_deg + 30, 80)))
    pts.append((y_re, H - SEC["roof_crown"])); tags.append("rail")
    for i in range(1, n + 1):                   # крыша — парабола к середине
        y = y_re * (1 - i / n)
        pts.append((y, H - SEC["roof_crown"] * (y / y_re) ** 2)); tags.append("roof")
    return pts, tags


def half_area(pts):
    poly = [(0, pts[0][1])] + pts + [(0, pts[-1][1])]
    return 0.5 * abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1])))


def seg_dist(px, pz, a, b):
    (x1, z1), (x2, z2) = a, b
    dx, dz = x2 - x1, z2 - z1
    u = max(0.0, min(1.0, ((px - x1) * dx + (pz - z1) * dz) / (dx * dx + dz * dz)))
    return math.hypot(px - x1 - u * dx, pz - z1 - u * dz)


def head_clear(pts, tags, y, z, r):
    """Наименьший зазор от головы до внутренней поверхности (наружная минус обивка) выше линии окон."""
    best = 1e9
    for a, b, tg in zip(pts, pts[1:], tags[1:]):
        if max(a[1], b[1]) < BELT:
            continue
        best = min(best, seg_dist(y, z, a, b) - TR[tg] - r)
    return best


def y_at(pts, z):
    for (y1, z1), (y2, z2) in zip(pts, pts[1:]):
        if z1 <= z <= z2 and z2 > z1:
            return y1 + (y2 - y1) * (z - z1) / (z2 - z1)
    return pts[-1][0]


def shoulder_clear(pts, tags, y_occ, z_sh):
    y_out = y_at(pts, z_sh)
    trim = TR["door"] if z_sh < BELT else TR["glass"]
    return y_out - trim - (y_occ + OC["shoulder_half"])


TYRES_M2 = 2 * 185 * SEC["z_bottom"] / 1e6


def frontal(theta):
    pts, _ = section(theta)
    return 2 * half_area(pts) / 1e6 + TYRES_M2 + FR["mirrors_m2"]


def occupant_checks(theta):
    out = {}
    for row, y_occ, zh in (("front", OC["y_front"], PKG["zf"]), ("rear", OC["y_rear"], PKG["zr"])):
        hd = HEADS[row]
        pts, tags = section(theta, gh_taper(hd["x"]))
        out[row] = {"head": head_clear(pts, tags, y_occ, hd["z"], hd["r"]),
                    "shoulder": shoulder_clear(pts, tags, y_occ, zh + OC["shoulder_above_h"])}
    return out


# ---------- 3. Сопряжение ----------
def blend_curves(dphi, s, n=81):
    """Кривизна вдоль зоны сопряжения длиной s для поворота касательной на dphi (рад)."""
    u = np.linspace(0, 1, n)
    k1 = np.full(n, dphi / s)                                   # G1: дуга, скачок кривизны на краях
    k2 = 2 * dphi / s * (1 - np.abs(2 * u - 1))                 # G2: две клотоиды, кривизна без скачка
    k3 = 2 * dphi / s * np.sin(np.pi * u) ** 2                  # G3: и производная кривизны без скачка
    return u * s, {"G1": k1, "G2": k2, "G3": k3}


def integrate(phi0, ks, ds, x0=0.0, z0=0.0):
    x, z, phi, out = x0, z0, phi0, [(x0, z0)]
    for k in ks:
        phi += k * ds
        x += math.cos(phi) * ds
        z += math.sin(phi) * ds
        out.append((x, z))
    return out


# ---------- 4. Панели ----------
def radius(span, drop):
    return (span / 2) ** 2 / (2 * drop) + drop / 2


def door_crown():
    zb, zs = SEC["z_bottom"], SEC["z_shoulder"]
    return radius(2 * (zs - zb), SEC["tuck_low"])               # парабола y = c(s/L)²: стрела c на полупролёте L


def panel_k(mat, t, rx, ry, a):
    E, nu = mat["E"] * 1e3, mat["nu"]
    reff = math.sqrt(rx * ry)
    k_shell = 4 * E * t ** 2 / (reff * math.sqrt(3 * (1 - nu ** 2)))
    D = E * t ** 3 / (12 * (1 - nu ** 2))
    k_plate = D / (0.0116 * a ** 2)
    return k_shell + k_plate, k_shell, k_plate


def t_for(mat, k_need, rx, ry, a):
    lo, hi = 0.1, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if panel_k(mat, mid, rx, ry, a)[0] < k_need:
            lo = mid
        else:
            hi = mid
    return hi


def panels():
    out = {}
    for key, c in CR.items():
        if c["span_y"] == "section":
            ry, span_y = door_crown(), 2 * (SEC["z_shoulder"] - SEC["z_bottom"])
        else:
            ry, span_y = radius(c["span_y"], c["drop_y"]), c["span_y"]
        rx = radius(c["span_x"], c["drop_x"])
        a = min(span_y, c["span_x"])
        out[key] = {"name": c["name"], "rx": rx, "ry": ry, "reff": math.sqrt(rx * ry), "a": a}
    return out


# ---------- 5. Лофт ----------
TOP = [SKM.build()["pts"][1]] + S["pts"][2:10]


def z_top(x):
    xs, zs = zip(*TOP)
    return float(np.interp(x, xs, zs))


def z_bot(x):
    return float(np.interp(x, [-LF, -LF + 300, TAIL - 300, TAIL], [220, SEC["z_bottom"], SEC["z_bottom"], 300]))


def y_plan(x):
    half = W / 2
    rf, rr = PL["front_corner_r"], PL["rear_corner_r"]
    d = x + LF
    if d < rf:
        return half - rf + math.sqrt(max(rf ** 2 - (rf - d) ** 2, 0)) * 1.0 + 0.0
    d = TAIL - x
    if d < rr:
        return half - rr + math.sqrt(max(rr ** 2 - (rr - d) ** 2, 0))
    return half


def gh_taper(x):
    """Сужение остекления в плане: 0 у стойки B, к концам крыши — до roof_plan_taper_front / roof_plan_taper."""
    if x <= X_B:
        u = (X_B - x) / max(X_B - S["x_header"], 1.0)
        return SEC["roof_plan_taper_front"] * min(1.0, u) ** 2
    u = (x - X_B) / max(S["x_roof_end"] - X_B, 1.0)
    return SEC["roof_plan_taper"] * min(1.0, u) ** 2


def ring(x, theta, n=72):
    pts, _ = section(theta, gh_taper(x))
    shift = y_plan(x) - W / 2
    zb, zt = z_bot(x), z_top(x)
    cap = 30 if zt < BELT else SEC["roof_crown"]
    cont = []
    for y, z in pts:
        if z < zb:
            continue
        if z > zt - cap:
            break
        yy = y + shift if z <= BELT else y + shift * 0.6
        cont.append((max(yy, 1.0), z))
    if not cont:
        cont = [(max(y_plan(x) - 30, 1.0), zb)]
    yc = y_at(pts, max(min(zt - cap, H - SEC["roof_crown"]), zb)) + (shift if zt - cap <= BELT else shift * 0.6)
    yc = max(min(yc, cont[-1][0] + 5), 1.0)
    chain = [(0.0, zb), (cont[0][0], zb)] + cont + [(yc, zt - cap)]
    for i in range(1, 9):
        y = yc * (1 - i / 8)
        chain.append((y, zt - cap * (y / yc) ** 2))
    c = np.array(chain)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
    tt = np.linspace(0, seg[-1], n)
    yy, zz = np.interp(tt, seg, c[:, 0]), np.interp(tt, seg, c[:, 1])
    return yy, zz


def loft(theta, step=20):
    xs = np.arange(-LF, TAIL + 1e-6, step)
    rings = []
    for x in xs:
        yy, zz = ring(float(x), theta)
        full = [(x, -y, z) for y, z in zip(yy[::-1], zz[::-1])] + [(x, y, z) for y, z in zip(yy[1:-1], zz[1:-1])]
        rings.append(full)
    m = len(rings[0])
    V = np.array([p for r in rings for p in r], dtype=float)
    F = []
    for i in range(len(rings) - 1):
        for j in range(m):
            a, b = i * m + j, i * m + (j + 1) % m
            c, d = a + m, b + m
            F += [(a, b, c), (b, d, c)]
    for i, flip in ((0, False), (len(rings) - 1, True)):   # торцы — веером от центра
        ctr = len(V)
        V = np.vstack([V, V[i * m:(i + 1) * m].mean(axis=0)])
        for j in range(m):
            a, b = i * m + j, i * m + (j + 1) % m
            F.append((ctr, a, b) if not flip else (ctr, b, a))
    return V, np.array(F)


def classify(V, F):
    tri = V[F]
    cen = tri.mean(axis=1)
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(nrm, axis=1) / 2
    nrm = nrm / np.maximum(np.linalg.norm(nrm, axis=1)[:, None], 1e-9)
    cx = np.where(nrm[:, 0] * 0 + 1, 0, 0)
    tw = math.tan(rad(PF["windscreen_deg"]))
    tb = math.tan(rad(PF["backlight_deg"]))
    z_edge = H - PF["roof_drop"]
    dl = SF["dlo"]
    z_gt = H - SEC["roof_crown"] - SEC["rail_h"]
    labels = []
    for (x, y, z), (nx, ny, nz) in zip(cen, nrm):
        side = abs(ny) >= 0.6
        top = nz > 0.3 and not side
        x_ws = S["x_cowl"] + (z - S["z_cowl"]) / tw
        x_bl = S["x_roof_end"] + (z_edge - z) / tb
        if nz < -0.5:
            lab = "днище"
        elif top and S["x_cowl"] <= x <= S["x_header"] and z > S["z_cowl"] and abs(y) < SKM.LM["glass_width"] / 2:
            lab = "ветровое стекло"
        elif top and S["x_roof_end"] <= x <= S["x_deck"] and z > PF["deck_z"] and abs(y) < SKM.LM["glass_width"] / 2:
            lab = "заднее стекло"
        elif side and BELT + 10 < z < z_gt and x >= x_ws + dl["a_pillar"] and x <= x_bl - dl["c_pillar"] \
                and abs(x - X_B) > dl["b_pillar"] / 2:
            lab = "боковые стёкла"
        elif top and x < S["x_cowl"] and z > 650:
            lab = "капот"
        elif top and S["x_header"] < x < S["x_roof_end"]:
            lab = "крыша"
        elif top and x > S["x_deck"] and z > PF["deck_z"] - 100:
            lab = "крышка багажника"
        elif x < -LF + 250 or (x > TAIL - 250 and z < PF["deck_z"] - 100):
            lab = "бамперы"
        else:
            lab = "боковины, двери, стойки"
        labels.append(lab)
    return np.array(labels), area


# ---------- Багажник по объёму ----------
def trunk_inside(x, y, z):
    """Точка внутри багажника: за наклонной спинкой, над полом, под крышкой, между обивками и арками."""
    x0 = VL.x_rear_h + SKM.LM["seatback_behind_h"]
    if x < x0 + max(z - PKG["zr"], 0) * math.tan(rad(VL.OP.PO["torso_rear_deg"])) or x > TAIL - 60:
        return False
    if z < SKM.LM["trunk_floor_z"] or z > min(PF["deck_z"] - 50, z_top(x) - 50):
        return False
    zs = min(max(z, SEC["z_bottom"]), BELT)
    tuck = SEC["tuck_low"] * ((SEC["z_shoulder"] - zs) / (SEC["z_shoulder"] - SEC["z_bottom"])) ** 2 \
        if zs < SEC["z_shoulder"] else SEC["tuck_up"] * ((zs - SEC["z_shoulder"]) / (BELT - SEC["z_shoulder"])) ** 2
    half = y_plan(x) - tuck - (PL["trunk_wall"] if z < BELT - 200 else PL["trunk_wall_upper"])
    r_arch = RT + PL["arch_gap"]
    if (x - WB) ** 2 + (z - RT) ** 2 < r_arch ** 2 or (abs(x - WB) < r_arch and z < PL["tower_z"]):
        half = min(half, SKM.LM["trunk_width"] / 2)
    if z >= BELT - 200:
        half -= PL["hinge"]
    rc, tl = PL["rear_crash"], PL["tail_lamp"]
    if z < rc["z_top"] and x > TAIL - rc["depth"]:
        return False
    if z > tl["z_from"] and x > TAIL - tl["depth"] and abs(y) > y_plan(x) - tl["width"]:
        return False
    return abs(y) <= half


def trunk_volume(g=25):
    """Геометрический объём и укладка брусков ISO 3832 (200 × 100 × 50 мм = 1 л) жадным перебором."""
    x0 = VL.x_rear_h + SKM.LM["seatback_behind_h"]
    xs = np.arange(x0, TAIL - 60, g) + g / 2
    ys = np.arange(-W / 2, W / 2, g) + g / 2
    zs = np.arange(SKM.LM["trunk_floor_z"], PF["deck_z"], g) + g / 2
    free = np.array([[[trunk_inside(x, y, z) for z in zs] for y in ys] for x in xs])
    geom = free.sum() * g ** 3 / 1e6
    dims = sorted({(200, 100, 50), (200, 50, 100), (100, 200, 50), (100, 50, 200), (50, 200, 100), (50, 100, 200)})
    n = 0
    nx, ny, nz = free.shape
    for k in range(nz):                     # снизу вверх, от спинки к корме, от середины к бокам
        for i in range(nx):
            for j in sorted(range(ny), key=lambda j: abs(j - ny / 2)):
                if not free[i, j, k]:
                    continue
                for dx, dy, dz in dims:
                    a, b, c = dx // g, dy // g, dz // g
                    if i + a <= nx and j + b <= ny and k + c <= nz and free[i:i + a, j:j + b, k:k + c].all():
                        free[i:i + a, j:j + b, k:k + c] = False
                        n += 1
                        break
    return geom, n


def sp(v, d=0):
    return f"{v:,.{d}f}".replace(",", " ").replace(".", ",")


if __name__ == "__main__":
    th0 = SEC["tumblehome_deg"]
    print("=== 1. Сечение у стойки B ===")
    pts, tags = section(th0)
    print(f"  ширина {W:.0f}, высота {H:.0f}; плечо на {SEC['z_shoulder']} мм, линия окон {BELT} мм")
    yb = W / 2 - SEC["tuck_up"] - SEC["glass_inset"]
    print(f"  стекло у линии окон: y = {yb:.0f} мм; завал {th0}°")
    oc = occupant_checks(th0)
    y_re = [p for p, t in zip(pts, tags) if t == "rail"][0][0]
    print(f"  ширина крыши по краям {2 * y_re:.0f} мм")
    for row in ("front", "rear"):
        print(f"  {'водитель' if row == 'front' else 'задний пассажир'}: голова — до края крыши {oc[row]['head']:.0f} мм"
              f" (нужно {OC['head_side_clear']}), плечо — до обивки {oc[row]['shoulder']:.0f} мм")

    print("\n=== 2. Лобовая площадь ===")
    A = frontal(th0)
    a2101 = FR["ref_2101"]["cxa"] / FR["ref_2101"]["cx"]
    wh2101 = 1.611 * 1.440
    print(f"  2101: A = {FR['ref_2101']['cxa']} / {FR['ref_2101']['cx']} = {a2101:.2f} м²; W·H = {wh2101:.2f} м²; доля {a2101 / wh2101:.3f}")
    print(f"  наша: A = {A:.2f} м² (кузов {A - TYRES_M2 - FR['mirrors_m2']:.2f} + шины {TYRES_M2:.3f} + зеркала {FR['mirrors_m2']});"
          f" W·H = {W * H / 1e6:.2f} м²; доля {A / (W * H / 1e6):.3f}")
    cxa_t, cxa_th = 0.70, 0.75
    print(f"  для CxA = {cxa_t} м² (цель R-AERO-01) нужен Cx = {cxa_t / A:.3f}; для порога {cxa_th} — {cxa_th / A:.3f}")
    print(f"  {'завал':>6}{'A, м²':>8}{'Cx цели':>9}{'крыша':>7}{'голова пер.':>12}{'голова задн.':>13}{'плечо':>7}")
    rows_th = []
    for th in range(10, 38, 2):
        A_ = frontal(th)
        o = occupant_checks(th)
        p_, t_ = section(th)
        yr = [p for p, t in zip(p_, t_) if t == "rail"][0][0]
        ok = min(o["front"]["head"], o["rear"]["head"]) >= OC["head_side_clear"]
        rows_th.append({"th": th, "A": round(A_, 3), "cx": round(cxa_t / A_, 3), "roof": round(2 * yr),
                        "hf": round(o["front"]["head"]), "hr": round(o["rear"]["head"]), "sh": round(o["rear"]["shoulder"])})
        print(f"  {th:>5}°{A_:>8.3f}{cxa_t / A_:>9.3f}{2 * yr:>7.0f}{o['front']['head']:>12.0f}{o['rear']['head']:>13.0f}"
              f"{min(o['front']['shoulder'], o['rear']['shoulder']):>7.0f}{'' if ok else '  мало места голове'}")

    print("\n=== 3. Сопряжение капота и ветрового стекла ===")
    phi_h = math.atan(S["hood_k"])
    dphi = rad(PF["windscreen_deg"]) - phi_h
    s_bl = SF["blend"]["length"]
    print(f"  капот поднимается назад на {deg(phi_h):.1f}°, стекло {PF['windscreen_deg']}°: касательная поворачивается на {deg(dphi):.1f}°")
    print(f"  зона сопряжения {s_bl} мм:")
    print(f"    G1 (дуга): R = {s_bl / dphi:.0f} мм по всей длине, на краях кривизна скачет 0 → 1/{s_bl / dphi:.0f}")
    print(f"    G2 (клотоиды): наименьший R = {s_bl / (2 * dphi):.0f} мм в середине, кривизна непрерывна")
    print(f"    G3 (синус²): наименьший R = {s_bl / (2 * dphi):.0f} мм, непрерывна и скорость изменения кривизны")
    sag = s_bl / dphi * (1 / math.cos(dphi / 2) - 1)
    print(f"  дуга «срезает» угол на {sag:.1f} мм от острой кромки")
    u, ks = blend_curves(dphi, s_bl)

    print("\n=== 4. Жёсткость панелей ===")
    mats = PN["materials"]
    print(f"  нагрузка {PN['load_n']} Н; цель {PN['target_n_mm']} Н/мм (прогиб {PN['load_n'] / PN['target_n_mm']:.1f} мм),"
          f" порог {PN['threshold_n_mm']} Н/мм")
    flat = panel_k(mats["сталь"], 0.7, 1e12, 1e12, 1000)[0]
    cr3 = panel_k(mats["сталь"], 0.7, 3000, 3000, 1000)
    print(f"  сталь 0,7 мм, пролёт 1 м: плоская {flat:.2f} Н/мм (прогиб {PN['load_n'] / flat:.0f} мм — линейная оценка);"
          f" выпуклая R 3 м: {cr3[0]:.0f} Н/мм (оболочка {cr3[1]:.0f} + пластина {cr3[2]:.2f})")
    print(f"  индекс массы при равной жёсткости:  ρ/√E (выпуклая)   ρ/∛E (плоская)")
    idx = {}
    for nm, m in mats.items():
        idx[nm] = (m["rho"] / math.sqrt(m["E"]), m["rho"] / m["E"] ** (1 / 3))
        print(f"    {nm:<9}{idx[nm][0]:>22.3f}{idx[nm][1]:>17.3f}")
    PNL = panels()
    print(f"  {'панель':<17}{'R поперёк':>10}{'R вдоль':>9}{'R эфф':>8}" + "".join(f"{nm + ' Н/мм':>13}" for nm in mats))
    tab = {}
    for key, p in PNL.items():
        line = f"  {p['name']:<17}{p['ry']:>10.0f}{p['rx']:>9.0f}{p['reff']:>8.0f}"
        tab[key] = {}
        for nm, m in mats.items():
            k = panel_k(m, m["t"], p["rx"], p["ry"], p["a"])[0]
            t_need = t_for(m, PN["target_n_mm"], p["rx"], p["ry"], p["a"])
            tab[key][nm] = {"k": k, "t": t_need, "kg": max(t_need, m["t"]) * m["rho"]}
            line += f"{k:>13.0f}"
        print(line)
    print(f"  толщина для цели {PN['target_n_mm']} Н/мм и масса, кг/м² (не тоньше базовой):")
    for key, p in PNL.items():
        print(f"  {p['name']:<17}" + "".join(f"{nm}: {tab[key][nm]['t']:.2f} мм / {tab[key][nm]['kg']:.1f}   " for nm in mats))
    print(f"  во сколько раз увеличить стрелы выпуклости, чтобы панель базовой толщины держала цель:")
    need_f = {}
    for key, p in PNL.items():
        c = CR[key]
        row = []
        for nm, m in mats.items():
            def k_of(f):
                ry = door_crown() / f if c["span_y"] == "section" else radius(c["span_y"], c["drop_y"] * f)
                return panel_k(m, m["t"], radius(c["span_x"], c["drop_x"] * f), ry, p["a"])[0]
            lo, hi = 0.05, 20.0
            for _ in range(60):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if k_of(mid) < PN["target_n_mm"] else (lo, mid)
            row.append(hi)
        need_f[key] = row
        print(f"  {p['name']:<17}" + "".join(f"{nm}: ×{f:.2f}   " for nm, f in zip(mats, row)))
    # какая выпуклость нужна капоту из SMC базовой толщины
    m = mats["SMC"]
    E, nu = m["E"] * 1e3, m["nu"]
    r_need = 4 * E * m["t"] ** 2 / (PN["target_n_mm"] * math.sqrt(3 * (1 - nu ** 2)))
    print(f"  SMC {m['t']} мм держит цель при R эфф ≤ {r_need:.0f} мм; сталь {mats['сталь']['t']} мм — при R эфф ≤ "
          f"{4 * mats['сталь']['E'] * 1e3 * 0.49 / (PN['target_n_mm'] * math.sqrt(3 * (1 - 0.09))):.0f} мм")

    print("\n=== 5. Объёмная модель ===")
    V, F = loft(th0)
    lab, area = classify(V, F)
    groups = {}
    for g in dict.fromkeys(lab):
        groups[g] = float(area[lab == g].sum()) / 1e6
    order = ["капот", "крыша", "крышка багажника", "боковины, двери, стойки", "бамперы", "ветровое стекло", "боковые стёкла",
             "заднее стекло", "днище"]
    GK = SF["glass_kg_m2"]
    mat_choice = "SMC"
    mass = {}
    for g in order:
        a = groups.get(g, 0.0)
        if g == "ветровое стекло":
            kg = a * GK["windscreen"]
        elif g == "боковые стёкла":
            kg = a * GK["side"]
        elif g == "заднее стекло":
            kg = a * GK["back"]
        elif g == "бамперы":
            kg = a * 2.7
        elif g == "днище":
            kg = 0.0
        else:
            key = {"капот": "hood", "крыша": "roof", "крышка багажника": "deck", "боковины, двери, стойки": "door"}[g]
            kg = a * tab[key][mat_choice]["kg"]
        mass[g] = kg
        print(f"  {g:<20}{a:>6.2f} м²{kg:>8.1f} кг" + ("" if g != "днище" else "  (в бюджете платформы)"))
    tot_a = sum(groups.get(g, 0) for g in order if g != "днище")
    glass_a = sum(groups.get(g, 0) for g in ("ветровое стекло", "боковые стёкла", "заднее стекло"))
    glass_kg = sum(mass[g] for g in ("ветровое стекло", "боковые стёкла", "заднее стекло"))
    skin_kg = sum(mass[g] for g in ("капот", "крыша", "крышка багажника", "боковины, двери, стойки", "бамперы"))
    body = yaml.safe_load((ROOT / "models" / "project" / "systems.yaml").read_text(encoding="utf-8"))["systems"]["кузов"]["mass"]
    print(f"  наружная поверхность без днища {tot_a:.2f} м², из них стёкла {glass_a:.2f} м² ({glass_a / tot_a:.0%})")
    print(f"  стёкла {glass_kg:.0f} кг, наружные панели ({mat_choice}) и бамперы {skin_kg:.0f} кг; бюджет кузова {body} кг"
          f" → на каркас, внутренние панели дверей, петли, замки, герметики остаётся {body - glass_kg - skin_kg:.0f} кг")
    geom, vda = trunk_volume()
    print(f"  багажник: геометрический объём {geom:.0f} л; брусков ISO 3832 по 1 л уложено {vda} → {vda} л"
          f" (доля заполнения {vda / geom:.2f}); по силуэту гл. 3.1 — {S['trunk']:.0f} л, гл. 2.2 — 433 л")

    # glb
    try:
        import trimesh
        spec2 = importlib.util.spec_from_file_location("bp", ROOT / "models" / "scripts" / "build_package.py")
        BP = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(BP)
        scene = trimesh.Scene()
        Vg = np.c_[-V[:, 0], V[:, 2], V[:, 1]] / 1000.0
        glass_mask = np.isin(lab, ["ветровое стекло", "боковые стёкла", "заднее стекло"])
        for name, mask, rgba in (("body", ~glass_mask, [205, 210, 215, 255]), ("glass", glass_mask, [40, 60, 90, 230])):
            mm = trimesh.Trimesh(Vg, F[mask], process=True)
            mm.remove_unreferenced_vertices()
            scene.add_geometry(BP.colored(mm, rgba), node_name=name)
        for x in (0, WB):
            for side in (-1, 1):
                w = trimesh.creation.cylinder(radius=VL.D / 2000, height=0.185, sections=48)
                w.apply_translation([-x / 1000, VL.D / 2000, side * VL.TRACK / 2000])
                scene.add_geometry(BP.colored(w, [30, 30, 30, 255]), node_name=f"wheel_{x}_{side}")
        ground = trimesh.creation.box(extents=[(L + 1000) / 1000, 0.005, (W + 1000) / 1000])
        ground.apply_translation([-(L / 2 - LF) / 1000, -0.003, 0])
        scene.add_geometry(BP.colored(ground, [200, 200, 200, 255]), node_name="ground")
        out_glb = ROOT / "docs" / "assets" / "models" / "our_body.glb"
        scene.export(out_glb)
        print(f"  записано: {out_glb.relative_to(ROOT)} ({out_glb.stat().st_size / 1024:.0f} КБ)")
    except ImportError:
        print("  trimesh не установлен — 3D-модель не записана")

    out = {"W": W, "H": H, "belt": BELT, "sec": SEC, "trim": TR, "occ": OC, "heads": HEADS,
           "zf": PKG["zf"], "zr": PKG["zr"], "tyres_m2": TYRES_M2, "mirrors_m2": FR["mirrors_m2"],
           "cxa": [cxa_t, cxa_th], "a2101": a2101, "rows_th": rows_th,
           "blend": {"dphi": dphi, "s": s_bl, "phi_h": phi_h},
           "taper": {"front": gh_taper(HEADS["front"]["x"]), "rear": gh_taper(HEADS["rear"]["x"])}}
    path = ROOT / "docs" / "assets" / "data" / "surfaces.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
