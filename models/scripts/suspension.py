"""Глава 4.1. Кинематика подвески.

Решатель трёхмерной кинематики: кулак — твёрдое тело с шестью степенями свободы,
рычаги, стойка и рулевая тяга — уравнения связей; решение — scipy least_squares.

1. Стойка Макферсон: развал, схождение, наклоны оси поворота, плечо обката, центр крена,
   «антиклевок» при торможении — по ходу колеса. Подбор внутреннего шарнира тяги против бамп-стира.
2. Рулевая трапеция: углы внутреннего и наружного колеса, доля Аккермана, диаметр разворота.
3. Шина на полном повороте против лонжерона гл. 3.4.
4. Полузависимая балка: параллельный ход и крен (рычаг вращается вокруг оси «сайлентблок — центр сдвига»).
5. Пружины по частотам, просадка под полной нагрузкой и клиренс R-DUR-03.
6. Эталон 2101: двухрычажная подвеска и мост с поперечной тягой.

    python models/scripts/suspension.py
"""
import json
import math
from pathlib import Path

import numpy as np
import yaml
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot

ROOT = Path(__file__).resolve().parents[2]
SP = yaml.safe_load((ROOT / "models" / "project" / "suspension.yaml").read_text(encoding="utf-8"))
REQ = {r["id"]: r for r in yaml.safe_load((ROOT / "models" / "project" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]}
LAY = json.loads((ROOT / "docs" / "assets" / "data" / "layout.json").read_text(encoding="utf-8"))
W = SP["wheel"]
G0 = 9.81
X, Y, Z = np.eye(3)


def v(p):
    return np.array(p, dtype=float)


def spin_axis(camber, toe):
    """Ось вращения левого колеса (наружу) при развале и схождении в градусах (развал < 0 — верх внутрь)."""
    c, t = math.radians(camber), math.radians(toe)
    a = np.array([-math.sin(t) * math.cos(c), math.cos(t) * math.cos(c), -math.sin(c)])
    return a / np.linalg.norm(a)


def angles(a):
    camber = -math.degrees(math.asin(a[2]))
    toe = -math.degrees(math.atan2(a[0], a[1]))
    return camber, toe


def contact(wc, a, r):
    d = -Z - (-Z @ a) * a
    d /= np.linalg.norm(d)
    return wc + r * d


# ---------------- кулак как твёрдое тело ----------------
class Knuckle:
    def __init__(self, pts, wc, a, r):
        self.p0 = {k: v(p) for k, p in pts.items()}
        self.c0 = v(wc)
        self.a0 = a
        self.r = r

    def pose(self, q):
        R = Rot.from_rotvec(q[:3])
        def tf(p):
            return R.apply(p - self.c0) + self.c0 + q[3:]
        pts = {k: tf(p) for k, p in self.p0.items()}
        pts["WC"] = self.c0 + q[3:]
        a = R.apply(self.a0)
        pts["CP"] = contact(pts["WC"], a, self.r)
        return pts, a, R


class MacPherson:
    def __init__(self, cfg, track, r, tri=None):
        self.c = {k: v(cfg[k]) for k in ("T", "S", "BJ", "P1", "P2", "TRo", "TRi")}
        if tri is not None:
            self.c["TRi"] = v(tri)
        a0 = spin_axis(cfg["camber0"], cfg["toe0"])
        wc = np.array([0.0, track / 2, r])
        # колесо: центр на колее — точка контакта при развале смещается, поправляем центр
        cp = contact(wc, a0, r)
        wc = wc + np.array([0, track / 2 - cp[1], 0])
        self.k = Knuckle({"S": self.c["S"], "BJ": self.c["BJ"], "TRo": self.c["TRo"], "CPk": contact(wc, a0, r)}, wc, a0, r)
        self.d0 = (self.c["T"] - self.c["S"]) / np.linalg.norm(self.c["T"] - self.c["S"])
        self.L1 = np.linalg.norm(self.c["BJ"] - self.c["P1"])
        self.L2 = np.linalg.norm(self.c["BJ"] - self.c["P2"])
        self.Ltr = np.linalg.norm(self.c["TRo"] - self.c["TRi"])
        self.q = np.zeros(6)
        self.track = track

    def res(self, q, dz, rack):
        p, a, R = self.k.pose(q)
        d = R.apply(self.d0)
        e1 = np.cross(d, X); e1 /= np.linalg.norm(e1)
        e2 = np.cross(d, e1)
        w = self.c["T"] - p["S"]
        tri = self.c["TRi"] + rack * Y
        return [np.linalg.norm(p["BJ"] - self.c["P1"]) - self.L1, np.linalg.norm(p["BJ"] - self.c["P2"]) - self.L2,
                w @ e1, w @ e2, np.linalg.norm(p["TRo"] - tri) - self.Ltr, p["WC"][2] - (self.k.c0[2] + dz)]

    def solve(self, dz=0.0, rack=0.0, q0=None):
        x0 = self.q if q0 is None else q0
        sol = least_squares(self.res, x0, args=(dz, rack), method="lm", xtol=1e-13, ftol=1e-13)
        if np.max(np.abs(sol.fun)) > 1e-6:
            sol = least_squares(self.res, x0 + 1e-4, args=(dz, rack), method="lm", xtol=1e-13, ftol=1e-13)
        if np.max(np.abs(sol.fun)) > 1e-6:
            raise RuntimeError(f"кинематика не сошлась: ход {dz}, рейка {rack}, невязка {np.max(np.abs(sol.fun)):.2e}")
        self.q = sol.x
        p, a, R = self.k.pose(sol.x)
        if "T" in self.c:
            p["T"] = self.c["T"]
        return p, a

    def state(self, dz=0.0, rack=0.0):
        p, a = self.solve(dz, rack)
        cam, toe = angles(a)
        T, BJ = p["T"], p["BJ"]
        ax = (T - BJ) / np.linalg.norm(T - BJ)
        kpi = math.degrees(math.atan2(-ax[1], ax[2]))
        caster = math.degrees(math.atan2(ax[0], ax[2]))
        g = BJ - ax * (BJ[2] - p["CP"][2]) / ax[2]           # след оси поворота на дороге (дорога — на высоте пятна)
        scrub = p["CP"][1] - g[1]
        trail = p["CP"][0] - g[0]
        strut = np.linalg.norm(T - p["S"])
        return {"dz": dz, "camber": cam, "toe": toe, "kpi": kpi, "caster": caster, "scrub": scrub, "trail": trail,
                "strut": strut, "pts": p, "a": a}

    def derivs(self, dz, h=2.0):
        s1, s2 = self.state(dz - h), self.state(dz + h)
        dcp = (s2["pts"]["CP"] - s1["pts"]["CP"]) / (2 * h)
        dwc = (s2["pts"]["CPk"] - s1["pts"]["CPk"]) / (2 * h)   # точка пятна, связанная с кулаком — для тормозных сил
        mr = -(s2["strut"] - s1["strut"]) / (2 * h)
        self.state(dz)
        return dcp, dwc, mr


class DoubleWishbone(MacPherson):
    """Эталон 2101: верхний и нижний рычаги."""

    def __init__(self, cfg, track, r):
        self.c = {k: v(cfg[k]) for k in ("UBJ", "LBJ", "UP1", "UP2", "LP1", "LP2", "TRo", "TRi")}
        a0 = spin_axis(0.5, 0.0)
        wc = np.array([0.0, track / 2, r])
        cp = contact(wc, a0, r)
        wc = wc + np.array([0, track / 2 - cp[1], 0])
        self.k = Knuckle({"UBJ": self.c["UBJ"], "LBJ": self.c["LBJ"], "TRo": self.c["TRo"], "CPk": contact(wc, a0, r)}, wc, a0, r)
        self.Ls = [np.linalg.norm(self.c[a] - self.c[b]) for a, b in
                   (("UBJ", "UP1"), ("UBJ", "UP2"), ("LBJ", "LP1"), ("LBJ", "LP2"), ("TRo", "TRi"))]
        self.q = np.zeros(6)
        self.track = track

    def res(self, q, dz, rack):
        p, a, R = self.k.pose(q)
        c = self.c
        tri = c["TRi"] + rack * Y
        d = [np.linalg.norm(p["UBJ"] - c["UP1"]), np.linalg.norm(p["UBJ"] - c["UP2"]),
             np.linalg.norm(p["LBJ"] - c["LP1"]), np.linalg.norm(p["LBJ"] - c["LP2"]), np.linalg.norm(p["TRo"] - tri)]
        return [d[i] - self.Ls[i] for i in range(5)] + [p["WC"][2] - (self.k.c0[2] + dz)]

    def state(self, dz=0.0, rack=0.0):
        p, a = self.solve(dz, rack)
        cam, toe = angles(a)
        return {"dz": dz, "camber": cam, "toe": toe, "pts": p, "a": a, "strut": 0.0}


def roll_center(sus, dz=0.0):
    dcp, dwc, _ = sus.derivs(dz)
    return sus.track / 2 * dcp[1], dcp, dwc


# ---------------- полузависимая балка ----------------
class TwistBeam:
    def __init__(self, cfg, track, r, wb, Sc=None):
        self.B = v(cfg["B"])
        self.Sc = v(Sc if Sc is not None else cfg["Sc"])
        a0 = spin_axis(cfg["camber0"], cfg["toe0"])
        wc = np.array([wb, track / 2, r])
        cp = contact(wc, a0, r)
        self.wc0 = wc + np.array([0, track / 2 - cp[1], 0])
        self.a0, self.r, self.track = a0, r, track
        self.spring = np.array([cfg["spring_x"], self.wc0[1], self.wc0[2]])
        self.cpk = contact(self.wc0, a0, r)

    def move(self, phi_par, phi_roll):
        """phi_par — поворот обоих рычагов вокруг поперечной оси сайлентблоков; phi_roll — левого вокруг оси B–Sc."""
        R1 = Rot.from_rotvec(phi_par * Y)
        def t1(p):
            return R1.apply(p - self.B) + self.B
        Sc1 = t1(self.Sc)
        ax = (Sc1 - self.B) / np.linalg.norm(Sc1 - self.B)
        R2 = Rot.from_rotvec(phi_roll * ax)
        def tf(p):
            return R2.apply(t1(p) - self.B) + self.B
        wc = tf(self.wc0)
        a = (R2 * R1).apply(self.a0)
        return {"WC": wc, "CP": contact(wc, a, self.r), "a": a, "spring": tf(self.spring), "CPk": tf(self.cpk)}

    def for_dz(self, dz, mode):
        """Угол, дающий ход центра колеса dz: mode 'par' — параллельный, 'roll' — крен."""
        def f(ang):
            m = self.move(ang, 0) if mode == "par" else self.move(0, ang)
            return m["WC"][2] - self.wc0[2] - dz
        sgn = 1 if f(0.01) > f(-0.01) else -1
        lo, hi = -0.6, 0.6
        for _ in range(80):
            mid = (lo + hi) / 2
            if sgn * f(mid) < 0:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def state(self, dz, mode):
        ang = self.for_dz(dz, mode)
        m = self.move(ang, 0) if mode == "par" else self.move(0, ang)
        cam, toe = angles(m["a"])
        m.update({"camber": cam, "toe": toe, "dz": dz})
        return m

    def derivs(self, mode, h=2.0):
        s1, s2 = self.state(-h, mode), self.state(h, mode)
        return (s2["CP"] - s1["CP"]) / (2 * h), (s2["CPk"] - s1["CPk"]) / (2 * h), (s2["spring"][2] - s1["spring"][2]) / (2 * h)


def tyre_points(wc, a, r, w, n=72):
    """Точки внутренней боковины и протектора шины (внутрь — против оси вращения левого колеса)."""
    d1 = np.cross(a, Z); d1 /= np.linalg.norm(d1)
    d2 = np.cross(a, d1)
    pts = []
    for off in (-w / 2, -w / 4, 0.0, w / 4, w / 2):
        for i in range(n):
            t = 2 * math.pi * i / n
            pts.append(wc + off * a + r * (math.cos(t) * d1 + math.sin(t) * d2))
    return np.array(pts)


def main():
    out = {}
    tr, r, wb = W["track"], W["r_static"], W["wheelbase"]
    F = SP["front"]
    tv = SP["travel"]
    rd = SP["ride"]
    steps = list(range(-tv["rebound"], tv["bump"] + 1, tv["step"]))

    print("=== 0. Проверка решателя: точки после решения держат длины рычагов и тяги ===")
    ms = MacPherson(F, tr, r)
    s = ms.state(60)
    p = s["pts"]
    err = max(abs(np.linalg.norm(p["BJ"] - ms.c["P1"]) - ms.L1), abs(np.linalg.norm(p["BJ"] - ms.c["P2"]) - ms.L2),
              abs(np.linalg.norm(p["TRo"] - ms.c["TRi"]) - ms.Ltr))
    # центр крена «графически»: мгновенный центр в виде спереди — пересечение линии рычага и перпендикуляра к стойке
    ms.state(0)
    p0 = ms.state(0)["pts"]
    BJ, T, S = p0["BJ"][1:], ms.c["T"][1:], p0["S"][1:]
    # ось качания рычага пересекает поперечную плоскость шаровой опоры в точке Q — через неё идёт линия рычага в виде спереди
    P1, P2 = ms.c["P1"], ms.c["P2"]
    Q = P1 + (P2 - P1) * (p0["BJ"][0] - P1[0]) / (P2[0] - P1[0])
    Pm = Q[1:]
    d1 = BJ - Pm
    ds = T - S
    n2 = np.array([-ds[1], ds[0]])
    A = np.array([d1, -n2]).T
    tt = np.linalg.solve(A, T - Pm)
    IC = Pm + tt[0] * d1
    CP = p0["CP"][1:]
    k_ = (0 - CP[0]) / (IC[0] - CP[0])
    rc_graph = CP[1] + k_ * (IC[1] - CP[1])
    rc_num, _, _ = roll_center(ms, 0)
    print(f"  невязка длин при ходе +60 мм: {err:.1e} мм")
    print(f"  центр крена: графически (мгновенный центр) {rc_graph:5.1f} мм, через путь пятна контакта {rc_num:5.1f} мм")
    out["selftest"] = {"err": err, "rc_graph": rc_graph, "rc_num": rc_num}

    print("\n=== 1. Передняя подвеска: подбор внутреннего шарнира тяги против бамп-стира ===")
    ts = F["tri_search"]
    best = None
    grid = []
    for y in range(ts["y"][0], ts["y"][1] + 1, ts["y"][2]):
        for z in range(ts["z"][0], ts["z"][1] + 1, ts["z"][2]):
            m = MacPherson(F, tr, r, tri=[F["TRi"][0], y, z])
            toes = [m.state(dz)["toe"] for dz in (-tv["rebound"], -45, 0, 40, tv["bump"])]
            spread = max(toes) - min(toes)
            grid.append((y, z, spread))
            if best is None or spread < best[2]:
                best = (y, z, spread)
    m0 = MacPherson(F, tr, r)
    toes0 = [m0.state(dz)["toe"] for dz in (-tv["rebound"], -45, 0, 40, tv["bump"])]
    print(f"  исходная точка {F['TRi'][1:]}: размах схождения на ходе {-tv['rebound']}…+{tv['bump']} мм {max(toes0) - min(toes0):.2f}°")
    print(f"  лучшая y {best[0]}, z {best[1]}: размах {best[2]:.3f}°")
    out["tri"] = {"y": best[0], "z": best[1], "spread": best[2], "spread0": max(toes0) - min(toes0)}
    mf = MacPherson(F, tr, r, tri=[F["TRi"][0], best[0], best[1]])

    rows = []
    print(f"\n  {'ход':>5} {'развал':>7} {'схожд.':>7} {'KPI':>5} {'кастер':>6} {'обкат':>6} {'плечо':>6} {'ЦК':>5} {'стойка':>7}")
    for dz in steps:
        st = mf.state(dz)
        rc, dcp, dwc = roll_center(mf, dz)
        _, _, mr = mf.derivs(dz)
        row = {k: st[k] for k in ("dz", "camber", "toe", "kpi", "caster", "scrub", "trail", "strut")}
        row.update({"rc": rc, "mr": mr, "dxcp": dwc[0], "pts": {k: [round(float(x), 1) for x in st["pts"][k]] for k in ("T", "S", "BJ", "TRo", "WC", "CP")}})
        rows.append(row)
        if dz % 30 == 0 or dz in (tv["bump"], -tv["rebound"]):
            print(f"  {dz:+5d} {st['camber']:+7.2f} {st['toe']:+7.3f} {st['kpi']:5.1f} {st['caster']:6.1f} {st['scrub']:+6.1f} "
                  f"{st['trail']:+6.1f} {rc:5.0f} {st['strut']:7.1f}")
    out["front"] = rows
    out["geom"] = {k: [float(x) for x in mf.c[k]] for k in ("P1", "P2", "TRi", "T")}
    out["geom"].update({"track": tr, "r": r, "r_free": W["r_free"], "width": W["width"], "rail_y": SP["rail"]["y_outer"]})
    r0 = next(x for x in rows if x["dz"] == 0)
    cam_per_mm = (next(x for x in rows if x["dz"] == 40)["camber"] - next(x for x in rows if x["dz"] == -40)["camber"]) / 80
    roll_deg_per_mm = math.degrees(1 / (tr / 2))
    comp = -cam_per_mm / roll_deg_per_mm
    out["front_sum"] = {"cam_per_mm": cam_per_mm, "comp": comp}
    print(f"  (ход «+» — сжатие; ЦК — центр крена, мм над землёй; обкат — плечо обката, «+» — наружу; плечо — вынос оси вперёд)")
    print(f"  развал на сжатии {cam_per_mm * 50:+.2f}° на 50 мм; в крене колесо отрабатывает {comp * 100:.0f} % наклона кузова")

    h = rd["cg_height"]
    ad = -r0["dxcp"] * rd["brake_front"] * wb / h
    print(f"  «антиклевок» при торможении: {ad * 100:.0f} % (высота центра масс {h} мм — оценка)")
    out["anti_dive"] = ad

    print("\n=== 2. Рулевая трапеция ===")
    st = SP["steer"]
    def delta(rack):
        return -mf.state(0, rack)["toe"] + mf.state(0, 0)["toe"]
    # ход рейки, при котором внутреннее (левое при повороте налево) колесо повёрнуто на inner_target
    lo, hi = 0.0, 150.0
    sign = 1 if delta(20) > 0 else -1
    for _ in range(50):
        mid = (lo + hi) / 2
        if delta(sign * mid) < st["inner_target"]:
            lo = mid
        else:
            hi = mid
    rack_max = (lo + hi) / 2
    steer_rows = []
    kp_track = tr - 2 * r0["scrub"]
    for frac in np.linspace(0.1, 1.0, 10):
        s_ = sign * rack_max * frac
        di = delta(s_)
        do = -delta(-s_)
        do_ack = math.degrees(math.atan(1 / (1 / math.tan(math.radians(di)) + kp_track / wb)))
        ack = (di - do) / (di - do_ack) if di - do_ack > 1e-6 else 1.0
        steer_rows.append({"rack": abs(s_), "inner": di, "outer": do, "outer_ack": do_ack, "ack": ack})
    for x in steer_rows[1::3] + [steer_rows[-1]]:
        print(f"  рейка {x['rack']:5.1f} мм: внутреннее {x['inner']:5.1f}°, наружное {x['outer']:5.1f}° "
              f"(Аккерман {x['outer_ack']:5.1f}°) → доля Аккермана {x['ack'] * 100:3.0f} %")
    last = steer_rows[-1]
    D = 2 * wb / math.sin(math.radians(last["outer"])) / 1000
    D_ack = 2 * wb / math.sin(math.radians(last["outer_ack"])) / 1000
    print(f"  ход рейки {rack_max:.0f} мм на сторону; диаметр разворота {D:.2f} м (при полном Аккермане {D_ack:.2f} м); "
          f"R-PKG-02: цель {REQ['R-PKG-02']['target']['value']}, порог {REQ['R-PKG-02']['threshold']['value']} м")
    out["steer"] = {"rows": steer_rows, "rack_max": rack_max, "D": D, "D_ack": D_ack, "kp_track": kp_track}

    print("\n=== 3. Шина на полном повороте и лонжерон ===")
    rl = SP["rail"]
    clear_rows = []
    for dz in (0, 40, tv["bump"]):
        for lab, rk in (("прямо", 0.0), ("внутреннее на упоре", sign * rack_max)):
            stt = mf.state(dz, rk)
            pts = tyre_points(stt["pts"]["WC"], stt["a"], W["r_free"], W["width"])
            sel = pts[(pts[:, 2] >= rl["z"][0]) & (pts[:, 2] <= rl["z"][1]) & (pts[:, 0] >= rl["x"][0]) & (pts[:, 0] <= rl["x"][1])]
            ymin = sel[:, 1].min() if len(sel) else float("nan")
            gap = ymin - rl["y_outer"]
            clear_rows.append({"dz": dz, "pos": lab, "ymin": ymin, "gap": gap})
            print(f"  ход {dz:+3d}, {lab:<20}: шина доходит до y = {ymin:5.0f} мм; до стенки лонжерона (y {rl['y_outer']}) {gap:+5.0f} мм")
    worst = min(c["gap"] for c in clear_rows)
    need_y = min(c["ymin"] for c in clear_rows) - SP["arch_gap"]
    # какой угол допускает лонжерон гл. 3.4
    def gap_at(angle):
        lo_, hi_ = 0.0, 150.0
        for _ in range(40):
            mid = (lo_ + hi_) / 2
            if delta(sign * mid) < angle:
                lo_ = mid
            else:
                hi_ = mid
        g = 1e9
        for dz in (0, 40, tv["bump"]):
            stt = mf.state(dz, sign * lo_)
            pts = tyre_points(stt["pts"]["WC"], stt["a"], W["r_free"], W["width"])
            sel = pts[(pts[:, 2] >= rl["z"][0]) & (pts[:, 2] <= rl["z"][1]) & (pts[:, 0] >= rl["x"][0]) & (pts[:, 0] <= rl["x"][1])]
            g = min(g, sel[:, 1].min() - rl["y_outer"])
        return g
    lo_a, hi_a = 20.0, st["inner_target"]
    for _ in range(25):
        mid = (lo_a + hi_a) / 2
        if gap_at(mid) >= SP["arch_gap"]:
            lo_a = mid
        else:
            hi_a = mid
    ang_ok = lo_a
    # диаметр разворота при этом угле
    for x in steer_rows:
        pass
    def outer_for(angle):
        lo_, hi_ = 0.0, 150.0
        for _ in range(40):
            mid = (lo_ + hi_) / 2
            if delta(sign * mid) < angle:
                lo_ = mid
            else:
                hi_ = mid
        return -delta(-sign * lo_)
    D_ok = 2 * wb / math.sin(math.radians(outer_for(ang_ok))) / 1000
    print(f"  худший зазор {worst:+.0f} мм; чтобы держать {SP['arch_gap']} мм при {st['inner_target']}°, наружная стенка лонжерона "
          f"у колеса — не дальше y = {need_y:.0f} мм")
    print(f"  с лонжероном гл. 3.4 (стенка y {rl['y_outer']}) угол внутреннего колеса — не больше {ang_ok:.1f}°, разворот {D_ok:.2f} м")
    # компромисс: угол поворота ↔ разворот ↔ место между лонжеронами под поперечный агрегат
    rw = rd["bay_rail_width"]
    scan = []
    print(f"\n  {'угол':>5} {'наружн.':>8} {'разворот':>9} {'стенка ≤':>9} {'между лонж.':>12}")
    for ang in rd["steer_scan"] + [round(ang_ok, 1)]:
        lo_, hi_ = 0.0, 150.0
        for _ in range(40):
            mid = (lo_ + hi_) / 2
            if delta(sign * mid) < ang:
                lo_ = mid
            else:
                hi_ = mid
        ymin = 1e9
        for dz in (0, 40, tv["bump"]):
            stt = mf.state(dz, sign * lo_)
            pts = tyre_points(stt["pts"]["WC"], stt["a"], W["r_free"], W["width"])
            sel = pts[(pts[:, 2] >= rl["z"][0]) & (pts[:, 2] <= rl["z"][1]) & (pts[:, 0] >= rl["x"][0]) & (pts[:, 0] <= rl["x"][1])]
            ymin = min(ymin, sel[:, 1].min())
        wall = ymin - SP["arch_gap"]
        bay = 2 * (wall - rw)
        do_ = -delta(-sign * lo_)
        D_ = 2 * wb / math.sin(math.radians(do_)) / 1000
        scan.append({"inner": ang, "outer": do_, "D": D_, "wall": wall, "bay": bay})
        print(f"  {ang:5.1f} {do_:8.1f} {D_:8.2f} м {wall:8.0f} {bay:10.0f} мм")
    dec = next(x for x in scan if x["inner"] == st["pick"])
    print(f"  решение: внутреннее колесо {dec['inner']:.0f}°, разворот {dec['D']:.2f} м; наружная стенка лонжерона у колеса "
          f"y ≤ {dec['wall']:.0f} мм (было {rl['y_outer']}), между лонжеронами {dec['bay']:.0f} мм (гл. 2.2 закладывала 788)")
    out["clear"] = {"dec": dec, "rows": clear_rows, "worst": worst, "need_y": need_y, "ang_ok": ang_ok, "D_ok": D_ok, "scan": scan}

    print("\n=== 4. Задняя полузависимая балка ===")
    R_ = SP["rear"]
    rear_opts = []
    for Sc in R_["Sc_options"]:
        tb = TwistBeam(R_, tr, r, wb, Sc)
        dcp_p, dwc_p, dsp_p = tb.derivs("par")
        dcp_r, dwc_r, dsp_r = tb.derivs("roll")
        rc = tr / 2 * dcp_r[1]
        dz_deg = math.radians(1) * tr / 2           # ход колеса на 1° крена
        s_r = tb.state(dz_deg, "roll")
        s_0 = tb.state(0, "roll")
        dcam = s_r["camber"] - s_0["camber"]
        dtoe = s_r["toe"] - s_0["toe"]
        al = dwc_p[0] * (1 - SP["ride"]["brake_front"]) * wb / h
        rear_opts.append({"Sc": Sc, "rc": rc, "cam_roll": dcam, "toe_roll": dtoe, "comp": -dcam / 1.0, "anti_lift": al,
                          "mr": dsp_p, "mr_roll": dsp_r})
        print(f"  центр сдвига x {Sc[0]}, z {Sc[2]}: центр крена {rc:4.0f} мм; на 1° крена наружное колесо: развал {dcam:+.2f}°, "
              f"схождение {dtoe:+.3f}° ({'в сторону недостаточной' if dtoe > 0 else 'в сторону избыточной'} поворачиваемости); "
              f"антиподъём {al * 100:.0f} %")
    pick_r = next(o for o in rear_opts if o["Sc"] == R_["Sc"])
    tb = TwistBeam(R_, tr, r, wb)
    rear_curve = []
    for dz in steps:
        sp_ = tb.state(dz, "par")
        sr = tb.state(dz, "roll")
        rear_curve.append({"dz": dz, "camber_par": sp_["camber"], "toe_par": sp_["toe"], "camber_roll": sr["camber"], "toe_roll": sr["toe"],
                           "x_par": float(sp_["WC"][0])})
    out["rear"] = {"opts": rear_opts, "pick": pick_r, "curve": rear_curve}
    rf = next(x for x in rows if x["dz"] == 0)["rc"]
    print(f"  ось крена: спереди {rf:.0f} мм, сзади {pick_r['rc']:.0f} мм; центр масс {h} мм — плечо крена около "
          f"{h - (rf + (pick_r['rc'] - rf) * 0.45):.0f} мм")

    print("\n=== 5. Пружины, просадка и клиренс под полной нагрузкой ===")
    mr_f = r0["mr"]
    mr_r = pick_r["mr"]
    def sag_of(dF_n, k1, opt):
        if not opt.get("s1"):
            return dF_n / k1
        if dF_n <= k1 * opt["s1"]:
            return dF_n / k1
        return opt["s1"] + (dF_n - k1 * opt["s1"]) / (k1 * opt["ratio"])
    opts_out = []
    for opt in rd["rear_options"]:
        spring = []
        for key, var in LAY["variants"].items():
            mF = var["curb"] * var["front_curb"] / 2
            mR = var["curb"] * (1 - var["front_curb"]) / 2
            msF, msR = mF - rd["unsprung"]["front"], mR - rd["unsprung"]["rear"]
            kwF = msF * (2 * math.pi * rd["f_front"]) ** 2 / 1000     # Н/мм
            kwR = msR * (2 * math.pi * opt["f"]) ** 2 / 1000
            dmF = (var["laden"] * var["front_laden"] - var["curb"] * var["front_curb"]) / 2
            dmR = (var["laden"] * (1 - var["front_laden"]) - var["curb"] * (1 - var["front_curb"])) / 2
            dF = dmF * G0 / kwF
            dR = sag_of(dmR * G0, kwR, opt)
            kR_l = kwR * (opt["ratio"] if opt.get("s1") and dR > opt["s1"] else 1)
            fR_l = math.sqrt(kR_l * 1000 / (msR + dmR)) / (2 * math.pi)
            fF_l = math.sqrt(kwF * 1000 / (msF + dmF)) / (2 * math.pi)
            sag = max(dF + (dR - dF) * x / wb for x in (LAY["z1"]["x0"], LAY["z2"]["x1"]))
            spring.append({"key": key, "text": var["text"], "kwF": kwF, "kwR": kwR, "ksF": kwF / mr_f ** 2, "ksR": kwR / mr_r ** 2,
                           "dF": dF, "dR": dR, "sag": sag, "fF_l": fF_l, "fR_l": fR_l})
        sg = max(x["sag"] for x in spring)
        opts_out.append({"key": opt["key"], "name": opt["name"], "rows": spring, "sag": sg,
                         "curb_clear": REQ["R-DUR-03"]["target"]["value"] + sg, "fR_l": min(x["fR_l"] for x in spring)})
        print(f"  задние пружины — {opt['name']}:")
        for x in spring:
            print(f"    {x['text']:<34} колесо {x['kwF']:4.1f} / {x['kwR']:4.1f} Н/мм, пружина {x['ksF']:4.1f} / {x['ksR']:4.1f} Н/мм; "
                  f"просадка с грузом {x['dF']:3.0f} / {x['dR']:3.0f} мм; частоты с грузом {x['fF_l']:.2f} / {x['fR_l']:.2f} Гц")
        print(f"    → под отсеком просадка до {sg:.0f} мм: снаряжённая машина — {REQ['R-DUR-03']['target']['value'] + sg:.0f} мм над землёй")
    pick_s = next(o for o in opts_out if o["key"] == rd["rear_pick"])
    need = REQ["R-DUR-03"]["target"]["value"]
    bump_left = tv["bump"] - max(x["dF"] for x in pick_s["rows"])
    print(f"  передаточное число: стойка {mr_f:.2f}, балка {mr_r:.2f} (ход пружины на ход колеса)")
    print(f"  выбор: {pick_s['name']} — снаряжённая машина {pick_s['curb_clear']:.0f} мм, под полной нагрузкой {need} мм (R-DUR-03)")
    print(f"  ход сжатия от полной нагрузки до отбойника спереди: {bump_left:.0f} мм из {tv['bump']}")
    out["springs"] = {"opts": opts_out, "pick": rd["rear_pick"], "mr_f": mr_f, "mr_r": mr_r, "curb_clear": pick_s["curb_clear"],
                      "sag": pick_s["sag"], "bump_left": bump_left}

    print("\n=== 6. Эталон 2101: двухрычажная подвеска ===")
    rf_ = SP["ref_2101"]
    dw = DoubleWishbone(rf_, rf_["track"], rf_["r_static"])
    ref_rows = []
    for dz in steps:
        s_ = dw.state(dz)
        rc_, _, _ = roll_center(dw, dz)
        ref_rows.append({"dz": dz, "camber": s_["camber"], "toe": s_["toe"], "rc": rc_})
    cam2101 = (next(x for x in ref_rows if x["dz"] == 40)["camber"] - next(x for x in ref_rows if x["dz"] == -40)["camber"]) / 80
    comp2101 = -cam2101 / math.degrees(1 / (rf_["track"] / 2))
    rc2101 = next(x for x in ref_rows if x["dz"] == 0)["rc"]
    print(f"  центр крена спереди {rc2101:.0f} мм, сзади — поперечная тяга моста около {rf_['panhard_z']} мм (оценка)")
    print(f"  развал на сжатии {cam2101 * 50:+.2f}° на 50 мм; в крене колесо отрабатывает {comp2101 * 100:.0f} % наклона кузова "
          f"(Макферсон нашей машины — {comp * 100:.0f} %)")
    print(f"  задний мост: колёса всегда перпендикулярны дороге — развал в крене не меняется")
    al_ = rf_["alignment"]
    print(f"  заводские углы 2101 с нагрузкой: развал {al_['camber'][0]}°±{al_['camber'][1] * 60:.0f}′, "
          f"продольный наклон {al_['caster'][0]}°±{al_['caster'][1] * 60:.0f}′, схождение {al_['toe_mm'][0]}–{al_['toe_mm'][1]} мм")
    print(f"  наша машина в положении design: развал {r0['camber']:+.1f}°, продольный наклон {r0['caster']:.1f}°, "
          f"поперечный {r0['kpi']:.1f}°, обкат {r0['scrub']:+.0f} мм, вынос {r0['trail']:+.0f} мм")
    out["ref2101"] = {"rows": ref_rows, "rc": rc2101, "comp": comp2101, "cam_per_mm": cam2101}

    path = ROOT / "docs" / "assets" / "data" / "suspension.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
