"""Глава 3.5. Пассивная безопасность: смятие труб, лобовой и боковой удар, голова пешехода.

Лобовой удар — модель «машина + барьер» из жёстко-пластичных пружин: сила смятия каждой
ступени переднего свеса — по теории складывания тонкостенной трубы (Abramowicz, Jones 1984).
Импульс → OLC (нагрузка на «идеально пристёгнутого» человека), длина смятия, вдавливание щита.
Боковой удар — баланс энергии и пластические шарниры. Пешеход — две массы и HIC15.

    python models/scripts/crash.py
"""
import contextlib
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
P = yaml.safe_load((ROOT / "models" / "project" / "crash.yaml").read_text(encoding="utf-8"))
REQ = {r["id"]: r for r in yaml.safe_load((ROOT / "models" / "project" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]}
MAT = P["material"]
G0 = 9.81


# ---------------- смятие трубы ----------------
def sigma0(sy=None, su=None):
    return ((sy or MAT["sigma_y"]) + (su or MAT["sigma_u"])) / 2


def crush_force(b, h, t, s0, V=0.0):
    """Средняя сила смятия прямоугольной трубы, Н (Abramowicz, Jones 1984) с поправкой Купера — Саймондса."""
    c = (b + h) / 2
    Ps = P["crush_K"] * s0 * t ** (5 / 3) * c ** (1 / 3)
    cs = MAT["cowper_symonds"]
    rate = MAT["strain_rate_k"] * V / (c / 1000)
    return Ps * (1 + (rate / cs["D"]) ** (1 / cs["q"])) if V > 0 else Ps


def plastic_moment(b, h, t, sy):
    """Пластический момент трубы при изгибе по высоте h, Н·мм."""
    Z = (b * h ** 2 - (b - 2 * t) * (h - 2 * t) ** 2) / 4
    return sy * Z


# ---------------- лобовой удар ----------------
class Front:
    """Передний свес как ступенчатая жёстко-пластичная пружина."""

    def __init__(self, fr, sec, overlap, s0, eta=None):
        self.fr, self.sec, self.overlap, self.s0 = fr, sec, overlap, s0
        offset = overlap < 0.99
        self.n_cb = 1 if offset else 2
        self.n_rail = (1 + fr["cross_share"]) if offset else 2
        self.eng = fr["engine_share_odb"] if offset else 1.0
        eff = P["stroke_eff"]
        self.x_cb0 = fr["bumper"]
        self.x_cb1 = fr["bumper"] + eff * fr["crash_box"]
        # мотор: перед ним бампер, коробки, радиатор (сжимается до 1/3 — оценка) и зазор
        self.x_eng = fr["bumper"] + fr["crash_box"] + fr["cooling"] * (2 / 3) + fr["engine_gap"]
        self.x_dash = self.x_eng + fr["engine_to_dash"]

    def force(self, d, V):
        fr, sec, s0 = self.fr, self.sec, self.s0
        if d < self.x_cb0:
            return fr["bumper_force"] * 1000
        if d < self.x_cb1 and sec.get("crash_box"):
            return self.n_cb * crush_force(*sec["crash_box"], s0, V)
        rail = sec["front_rail_rear"] if (d >= self.x_eng and sec.get("front_rail_rear")) else sec["front_rail"]
        F = self.n_rail * (crush_force(*rail, s0, V) + P["apron_factor"] * crush_force(*sec["apron"], s0, V))
        if d >= self.x_eng:
            F += self.eng * 2 * fr["subframe_force"] * 1000
        if d >= self.x_dash:
            F += fr["dash_k"] * (d - self.x_dash)
        return F


def barrier_force(kind, overlap_w, db):
    if kind != "odb":
        return math.inf
    o = P["odb"]
    if db < 0.8 * o["main_depth"]:
        return o["main_mpa"] * overlap_w * o["main_h"]
    if db < 0.8 * (o["main_depth"] + o["bumper_depth"]):
        return o["bumper_mpa"] * overlap_w * o["bumper_h"]
    return math.inf


def simulate(front, m, v_kmh, barrier, width, dt=2e-5):
    """Машина массой m врезается в барьер. Жёстко-пластичные пружины в ряд: мнётся та, что слабее."""
    v = v_kmh / 3.6
    ow = front.overlap * width
    t = dc = db = 0.0
    out = {"t": [0.0], "a": [0.0], "v": [v], "dc": [0.0], "db": [0.0]}
    while v > 0 and t < 0.3:
        Fc = front.force(dc, v)
        Fb = barrier_force(barrier, ow, db)
        if Fb < Fc:
            F = Fb; db += v * dt * 1000
        else:
            F = Fc; dc += v * dt * 1000
        a = F / m
        v -= a * dt
        t += dt
        out["t"].append(t); out["a"].append(a / G0); out["v"].append(max(v, 0)); out["dc"].append(dc); out["db"].append(db)
    return {k: np.array(x) for k, x in out.items()}


def olc(t, v):
    """Occupant Load Criterion: 65 мм свободного хода, затем постоянное замедление до 300 мм относительного хода."""
    v0 = v[0]
    pad = np.arange(1, 20001) * (t[1] - t[0]) + t[-1]      # машина остановилась — человек ещё движется
    t = np.concatenate([t, pad[pad < t[-1] + 0.2]])
    v = np.concatenate([v, np.zeros(len(t) - len(v))])
    dt = np.diff(t, prepend=0)
    x_rel = np.cumsum((v0 - v) * dt)
    i1 = int(np.searchsorted(x_rel, P["olc"]["free"]))
    if i1 >= len(t):
        return 0.0
    t1 = t[i1]

    def travel(a):
        vo = v0 - a * (t - t1)
        rel = x_rel[i1] + np.cumsum(np.where(t >= t1, (vo - v) * dt, 0))
        j = np.argmax((t > t1) & (vo <= v)) if np.any((t > t1) & (vo <= v)) else len(t) - 1
        return rel[j]
    lo, hi = 1.0, 2000.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if travel(mid) > P["olc"]["total"]:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2 / G0


def summarize(r, front):
    dmax = r["dc"][-1]
    return {"dur": r["t"][-1] * 1000, "peak": r["a"].max(), "mean": (r["v"][0] / r["t"][-1]) / G0,
            "crush": dmax, "barrier": r["db"][-1], "intrusion": max(0.0, dmax - front.x_dash),
            "olc": olc(r["t"], r["v"]), "x_dash": front.x_dash, "x_eng": front.x_eng}


def run_test(key, sec, mass, fr=None, s0=None, width=None):
    T = P["tests"][key]
    fr = fr or P["front"]
    s0 = s0 or sigma0()
    width = width or P["masses"]["width"]
    front = Front(fr, sec, T["overlap"], s0)
    r = simulate(front, mass, T["v"], T["barrier"], width)
    return r, summarize(r, front), front


def pack_pulse(r, step=0.001):
    idx = np.searchsorted(r["t"], np.arange(0, r["t"][-1], step))
    return {"t": [round(float(r["t"][i]) * 1000, 1) for i in idx], "a": [round(float(r["a"][i]), 2) for i in idx],
            "v": [round(float(r["v"][i]) * 3.6, 2) for i in idx], "dc": [round(float(r["dc"][i])) for i in idx],
            "db": [round(float(r["db"][i])) for i in idx]}


# ---------------- боковой удар ----------------
def side_impact(cfg):
    m1, m2, v = cfg["mdb_kg"], cfg["car_kg"], cfg["v"] / 3.6
    mu = m1 * m2 / (m1 + m2)
    E = 0.5 * mu * v ** 2 * 1000          # Н·мм
    bp = cfg["b_pillar"]
    s_y = MAT["sigma_y"]
    Mp_b = plastic_moment(bp["b"], bp["h"], bp["t"], bp.get("sigma", s_y))
    a_ = 1000 - 290
    b_ = bp["L"] - a_
    F_bp = 2 * Mp_b * bp["L"] / (a_ * b_)
    db = cfg["door_beam"]
    F_db = db["n"] * 4 * plastic_moment(db["b"], db["h"], db["t"], db["sigma"]) / db["L"]
    sl = cfg["sill"]
    F_sill = 8 * plastic_moment(sl["b"], sl["h"], sl["t"], s_y) / sl["L"]
    fc = cfg["floor_cross"]
    F_fc = fc["n"] * crush_force(fc["b"], fc["h"], fc["t"], sigma0(), V=v / 2)
    F1 = F_bp + F_db
    F2 = F1 + F_sill + F_fc
    g = cfg["door_gap"]
    if E <= F1 * g:
        d = E / F1
    else:
        d = g + (E - F1 * g) / F2
    sill_d = max(0.0, d - g)
    margin = cfg["sill_zone"] - cfg["sill"]["b"] - sill_d
    return {"E": E / 1000, "mu": mu, "F_bp": F_bp, "F_db": F_db, "F_sill": F_sill, "F_fc": F_fc, "F1": F1, "F2": F2,
            "door": d, "sill": sill_d, "margin": margin}


# ---------------- пешеход ----------------
def hic15(t, a_g):
    """HIC с окном не длиннее 15 мс, a — в g, t — в с."""
    dt = t[1] - t[0]
    cum = np.concatenate([[0], np.cumsum(a_g) * dt])
    best = 0.0
    n = len(t)
    w = int(0.015 / dt)
    step = max(1, n // 1500)
    for i in range(0, n, step):
        j = np.arange(i + 1, min(n, i + w) + 1)
        T = (j - i) * dt
        avg = (cum[j] - cum[i]) / T
        val = np.max(T * np.clip(avg, 0, None) ** 2.5) if len(j) else 0
        best = max(best, val)
    return best


def head_impact(m_head, v_kmh, plateau, cfg, gap=None, dt=1e-6):
    gap = gap or cfg["gap"]
    mh, kc, kh, ke = cfg["hood_mass"], cfg["contact_k"] * 1000, cfg["hood_k"] * 1000, cfg["engine_k"] * 1000
    Fp = plateau * 1000
    xh = vh = 0.0
    xH, vH = 0.0, v_kmh / 3.6
    t = 0.0
    ts, ag, xs = [], [], []
    while t < 0.04:
        pen = xH - xh
        Fc = kc * pen if pen > 0 else 0.0
        x_mm = xh * 1000
        Fh = min(kh * xh, Fp)
        if x_mm > gap:
            Fh += ke * (xh - gap / 1000)
        aH = -Fc / m_head
        ah = (Fc - Fh) / mh
        vH += aH * dt; vh += ah * dt
        xH += vH * dt; xh += vh * dt
        t += dt
        ts.append(t); ag.append(-aH / G0); xs.append(xh * 1000)
        if vH <= 0 and pen <= 0:
            break
    ts, ag = np.array(ts), np.array(ag)
    return {"hic": hic15(ts, ag), "peak": ag.max(), "defl": max(xs), "bottom": max(xs) > gap}


def ideal_hic(v_kmh, s_mm):
    v = v_kmh / 3.6
    a = v ** 2 / (2 * s_mm / 1000)
    T = v / a
    ag = a / G0
    if T <= 0.015:
        return T * ag ** 2.5, ag, T
    return 0.015 * ag ** 2.5, ag, T


# ---------------- сценарий главы ----------------
def main():
    out = {}
    s0 = sigma0()
    sec0 = {k: list(v) for k, v in P["sections"].items()}
    heavy, light = P["masses"]["heavy"]["kg"], P["masses"]["light"]["kg"]

    print("=== 1. Смятие трубы: Абрамович — Джонс ===")
    print(f"  σ0 = (σт + σв)/2 = {s0:.0f} МПа (HSLA 340, оценка)")
    rows = []
    for nm, (b, h, t) in (("коробка 80×80×2,0", (80, 80, 2.0)), ("лонжерон 80×140×1,5 (гл. 3.4)", (80, 140, 1.5)),
                          ("лонжерон 80×140×2,0", (80, 140, 2.0)), ("лонжерон 80×140×2,5", (80, 140, 2.5)),
                          ("лонжерон 80×140×3,0", (80, 140, 3.0))):
        Ps = crush_force(b, h, t, s0)
        Pd = crush_force(b, h, t, s0, V=15.6)
        print(f"  {nm:<32} статика {Ps / 1000:6.1f} кН, при 56 км/ч {Pd / 1000:6.1f} кН (×{Pd / Ps:.2f})")
        rows.append({"name": nm, "Ps": Ps, "Pd": Pd})
    out["tube"] = {"rows": rows}
    fr0 = Front(P["front"], sec0, 1.0, s0)

    print("\n=== 2. Исходные сечения (гл. 3.4): лонжерон 80×140×1,5 ===")
    base = {}
    for key in ("odb56", "fw56", "fw50", "rcar15"):
        for mk, m in (("heavy", heavy), ("light", light)):
            r, s, f = run_test(key, sec0, m)
            base[f"{key}_{mk}"] = s
            print(f"  {P['tests'][key]['name']:<56} {m} кг: смятие {s['crush']:4.0f} мм (щит на {s['x_dash']:.0f}), "
                  f"барьер {s['barrier']:3.0f} мм, вдавливание щита {s['intrusion']:4.0f} мм, OLC {s['olc']:5.1f} g, пик {s['peak']:5.1f} g")
    out["base"] = base

    print("\n=== 3. Подбор: коробки, лонжероны (два участка) и нижний путь нагрузки (подрамник) ===")
    grid = []
    cb_stroke = fr0.x_cb1
    G_ = P["gauges"]
    for sf in P["front"]["subframe_options"]:
        fr = {**P["front"], "subframe_force": sf}
        for tcb in G_:
            for tf in G_:
                for trr in [x for x in G_ if x >= tf]:
                    sec = {"crash_box": [80, 80, tcb], "front_rail": [80, 140, tf], "front_rail_rear": [80, 140, trr], "apron": sec0["apron"]}
                    _, sr, _ = run_test("rcar15", sec, heavy, fr=fr)
                    ok_r = sr["crush"] <= cb_stroke and crush_force(80, 80, tcb, s0) < crush_force(80, 140, tf, s0)
                    if not ok_r:
                        continue
                    _, so, _ = run_test("odb56", sec, heavy, fr=fr)
                    _, sol, _ = run_test("odb56", sec, light, fr=fr)
                    _, sw, _ = run_test("fw50", sec, light, fr=fr)
                    grid.append({"cb": tcb, "rail": tf, "rail_r": trr, "sf": sf, "intr": so["intrusion"], "intr_l": sol["intrusion"],
                                 "olc50": sw["olc"], "rcar": sr["crush"]})
    print(f"  {'коробка':>8}{'лонж. спереди':>15}{'у мотора':>10}{'подрамник':>11}{'ODB тяж.: щит':>15}{'стена 50: OLC':>15}")
    for g in sorted(grid, key=lambda g: (g["intr"] > 0, g["olc50"]))[:10]:
        print(f"  {g['cb']:>8.1f}{g['rail']:>15.1f}{g['rail_r']:>10.1f}{g['sf']:>8} кН{g['intr']:>12.0f} мм{g['olc50']:>13.1f} g")
    print(f"  (всего вариантов, где ремонтный удар остаётся в коробках: {len(grid)}; показаны 10 с наименьшим OLC без вдавливания щита)")
    ok = [g for g in grid if g["intr"] <= 0]
    pick = min(ok, key=lambda g: (round(g["olc50"], 0), g["rail"] + g["rail_r"] + 0.02 * g["sf"]))
    out["grid"] = grid
    print(f"  выбор: коробки {pick['cb']} мм, лонжероны {pick['rail']} мм спереди и {pick['rail_r']} мм у мотора, подрамник {pick['sf']} кН на сторону")
    uni = [g for g in ok if g["rail"] == g["rail_r"]]
    if uni:
        u = min(uni, key=lambda g: (g["rail"], g["olc50"]))
        print(f"  для сравнения, лонжерон одной толщины: {u['rail']} мм, подрамник {u['sf']} кН → OLC {u['olc50']:.1f} g")
        out["uniform"] = u
    fr_d = {**P["front"], "subframe_force": pick["sf"]}
    sec_d = {"crash_box": [80, 80, pick["cb"]], "front_rail": [80, 140, pick["rail"]], "front_rail_rear": [80, 140, pick["rail_r"]], "apron": sec0["apron"]}

    print("\n=== 4. Решение: импульсы ===")
    pulses = {}
    dec = {}
    for key, mk, m in (("odb56", "heavy", heavy), ("odb56", "light", light), ("fw56", "light", light), ("fw50", "light", light),
                       ("fw56", "heavy", heavy), ("rcar15", "heavy", heavy)):
        r, s, f = run_test(key, sec_d, m, fr=fr_d)
        dec[f"{key}_{mk}"] = s
        pulses[f"{key}_{mk}"] = {"label": f"{P['tests'][key]['name']}, {m} кг", **pack_pulse(r), **s}
        print(f"  {P['tests'][key]['name']:<56} {m} кг: {s['dur']:3.0f} мс, смятие {s['crush']:4.0f} мм, барьер {s['barrier']:3.0f} мм, "
              f"щит {s['intrusion']:3.0f} мм, OLC {s['olc']:5.1f} g, пик {s['peak']:5.1f} g")
    for t_ in (1.5, 2.0):
        sec = {"crash_box": [80, 80, pick["cb"]], "front_rail": [80, 140, t_], "front_rail_rear": [80, 140, t_], "apron": sec0["apron"]}
        r, s, f = run_test("odb56", sec, heavy, fr=fr_d)
        pulses[f"rail{t_}"] = {"label": f"лонжероны {t_} мм целиком: смещённый удар, {heavy} кг", **pack_pulse(r), **s}
    out["decision"] = {"sections": sec_d, "subframe": pick["sf"], "tests": dec}
    f56 = dec["fw56_light"]
    print(f"  проверка по статистике: стена 56 км/ч, {light} кг — наше среднее замедление {f56['mean']:.1f} g, пик {f56['peak']:.1f} g, "
          f"до остановки {f56['dur']:.0f} мс, смятие {f56['crush']:.0f} мм; 86 машин (Glass 2002): средний пик 28,7 g, импульс около 120 мс")

    # масса и жёсткость каркаса с новыми лонжеронами
    with contextlib.redirect_stdout(io.StringIO()):
        import structure as S
    SD = json.loads((ROOT / "docs" / "assets" / "data" / "structure.json").read_text(encoding="utf-8"))
    st = {r_["key"]: (r_["b"], r_["h"], r_["t"]) for r_ in SD["decision"]["rows"]}
    m_old = S.build(st, SD["measures"])
    k_old, mass_old = m_old.torsion()[0], m_old.mass()[0]

    print("\n=== 5. Боковой удар: тележка 950 кг, 50 км/ч, барьер жёсткий (с запасом) ===")
    cfg = P["side"]
    side_rows = {}
    variants = [("base", "каркас гл. 3.4", {}),
                ("sill2", "порог 2,0 мм", {"sill": {**cfg["sill"], "t": 2.0}}),
                ("hs", "стойка B из горячештампованной стали", {"b_pillar": {**cfg["b_pillar"], **cfg["b_pillar_hs"]}}),
                ("hs_sill2", "стойка B горячей штамповки + порог 2,0 мм", {"b_pillar": {**cfg["b_pillar"], **cfg["b_pillar_hs"]}, "sill": {**cfg["sill"], "t": 2.0}}),
                ("hs_fc2", "стойка B горячей штамповки + поперечины пола 2,0 мм", {"b_pillar": {**cfg["b_pillar"], **cfg["b_pillar_hs"]},
                                                                                   "floor_cross": {**cfg["floor_cross"], "t": 2.0}}),
                ("hs_fc2_seat", "то же + поперечина под сиденьями (4 в ширине барьера)", {"b_pillar": {**cfg["b_pillar"], **cfg["b_pillar_hs"]},
                                                                                         "floor_cross": {**cfg["floor_cross"], "t": 2.0, "n": 4}}),
                ("all", "всё вместе: + порог 2,0 мм", {"b_pillar": {**cfg["b_pillar"], **cfg["b_pillar_hs"]}, "sill": {**cfg["sill"], "t": 2.0},
                                                      "floor_cross": {**cfg["floor_cross"], "t": 2.0, "n": 4}})]
    for key, label, mod in variants:
        c = {**cfg, **mod}
        s = side_impact(c)
        side_rows[key] = {"label": label, **s}
        print(f"  {label:<44} энергия {s['E'] / 1000:5.1f} кДж; силы: стойка B {s['F_bp'] / 1000:5.1f}, брусья {s['F_db'] / 1000:5.1f}, "
              f"порог {s['F_sill'] / 1000:5.1f}, поперечины {s['F_fc'] / 1000:5.1f} кН → дверь {s['door']:4.0f} мм, порог {s['sill']:4.0f} мм, "
              f"запас до отсека {s['margin']:+4.0f} мм")
    out["side"] = side_rows

    st2 = dict(st)
    st2["front_rail"] = (st["front_rail"][0], st["front_rail"][1], pick["rail_r"])   # целиком по толщине у мотора — с запасом
    order = ("hs", "hs_sill2", "hs_fc2", "hs_fc2_seat", "all")
    meet = [k for k in order if side_rows[k]["margin"] >= P["side"]["margin_target"]]
    side_pick = meet[0] if meet else max(order, key=lambda k: side_rows[k]["margin"])
    if side_pick in ("hs_fc2", "hs_fc2_seat", "all"):
        st2["floor_cross"] = (st["floor_cross"][0], st["floor_cross"][1], 2.0)
    if side_pick in ("hs_sill2", "all"):
        st2["sill"] = (st["sill"][0], st["sill"][1], 2.0)
    out["side_pick"] = side_pick
    print(f"  выбор: {side_rows[side_pick]['label']}")
    m_new = S.build(st2, SD["measures"])
    k_new, mass_new = m_new.torsion()[0], m_new.mass()[0]
    print(f"\n  каркас гл. 3.4: {mass_old:.0f} кг, {k_old / 1000:.1f} кН·м/°; с лонжеронами {pick['rail_r']} мм и мерами бокового удара:"
          f" {mass_new:.0f} кг ({mass_new - mass_old:+.1f}), {k_new / 1000:.1f} кН·м/°")
    # что даст сталь повышенной прочности (задел главе 3.6): та же сила смятия при меньшей толщине
    ah = P["ahss"]
    s_ah = sigma0(ah["sigma_y"], ah["sigma_u"])
    kt = (s0 / s_ah) ** (3 / 5)
    st3 = dict(st2)
    for gname in ("front_rail", "floor_cross"):
        b_, h_, t_ = st2[gname]
        st3[gname] = (b_, h_, round(max(t_ * kt, 1.5), 2))
    b_, h_, t_ = st2["sill"]
    st3["sill"] = (b_, h_, round(max(t_ * MAT["sigma_y"] / ah["sigma_y"], 1.5), 2))
    m_ah = S.build(st3, SD["measures"])
    k_ah, mass_ah = m_ah.torsion()[0], m_ah.mass()[0]
    print(f"  если лонжероны, поперечины и пороги из {ah['name']}: толщины × {kt:.2f} (смятие), каркас {mass_ah:.0f} кг "
          f"({mass_ah - mass_old:+.1f} к гл. 3.4), {k_ah / 1000:.1f} кН·м/°")
    out["frame"] = {"mass_old": mass_old, "mass_new": mass_new, "k_old": k_old, "k_new": k_new, "side_pick": side_pick,
                    "mass_ahss": mass_ah, "k_ahss": k_ah, "t_ahss": {g: st3[g][2] for g in ("front_rail", "floor_cross", "sill")}}

    print("\n=== 6. Голова пешехода: 35 км/ч, зазор до мотора 80 мм ===")
    pc = P["pedestrian"]
    for s_ in (40, 60, 80, 100):
        h, ag, T = ideal_hic(pc["v"], s_)
        print(f"  идеальный капот (постоянное замедление) на {s_:3d} мм: {ag:5.1f} g, {T * 1000:4.1f} мс, HIC15 {h:5.0f}")
    ped = []
    for name, m in pc["heads"].items():
        for Fp in pc["plateau_kn"]:
            rr = head_impact(m, pc["v"], Fp, pc)
            ped.append({"head": name, "m": m, "Fp": Fp, **rr})
            print(f"  {('взрослая' if name == 'adult' else 'детская')} голова {m} кг, капот проваливается при {Fp:.1f} кН: "
                  f"HIC15 {rr['hic']:5.0f}, пик {rr['peak']:5.0f} g, прогиб {rr['defl']:4.0f} мм{' — удар о мотор' if rr['bottom'] else ''}")
    out["ped"] = ped
    good = [p for p in ped if p["hic"] <= 1000]
    by = {}
    for p in ped:
        by.setdefault(p["Fp"], []).append(p["hic"])
    win = [Fp for Fp, hs in by.items() if max(hs) <= 1000]
    print(f"  обе головы ≤ 1000 при силе провала капота: {', '.join(f'{x:.1f}' for x in win) if win else 'нет'} кН")
    out["ped_window"] = win
    print("  детская голова, провал при 2,5 кН — как влияет масса капота под головой:")
    hm = []
    for mh in pc["hood_mass_scan"]:
        rr = head_impact(pc["heads"]["child"], pc["v"], 2.5, {**pc, "hood_mass": mh})
        ra = head_impact(pc["heads"]["adult"], pc["v"], 2.5, {**pc, "hood_mass": mh})
        hm.append({"mh": mh, "child": rr["hic"], "adult": ra["hic"], "defl_a": ra["defl"]})
        print(f"    {mh:.1f} кг: детская HIC15 {rr['hic']:5.0f}, взрослая {ra['hic']:5.0f} (прогиб {ra['defl']:.0f} мм)")
    out["ped_mass"] = hm
    dd = pc["decision"]
    pdec = {}
    for name, m in pc["heads"].items():
        rr = head_impact(m, pc["v"], dd["plateau"], {**pc, "hood_mass": dd["hood_mass"]})
        pdec[name] = rr
    print(f"  решение: масса капота под головой ≤ {dd['hood_mass']} кг, провал при {dd['plateau']} кН → взрослая HIC15 {pdec['adult']['hic']:.0f} "
          f"(прогиб {pdec['adult']['defl']:.0f} мм), детская {pdec['child']['hic']:.0f} (прогиб {pdec['child']['defl']:.0f} мм)")
    out["ped_decision"] = {k: {"hic": v["hic"], "defl": v["defl"]} for k, v in pdec.items()}

    print("\n=== 7. Эталон: ВАЗ-2101 в смещённом ударе ===")
    R = P["ref_2101"]
    s21 = sigma0(R["sigma_y"], R["sigma_u"])
    sec21 = {"crash_box": None, "front_rail": R["rail"], "apron": R["apron"]}
    ref = {}
    for v in R["v"]:
        front = Front(R["front"], sec21, 0.4, s21)
        r = simulate(front, R["mass"], v, "odb", R["width"])
        s = summarize(r, front)
        ref[str(v)] = s
        pulses[f"ref{v}"] = {"label": f"ВАЗ-2101: смещённый удар, {v} км/ч, {R['mass']} кг", **pack_pulse(r), **s}
        print(f"  {v} км/ч: смятие {s['crush']:4.0f} мм (мотор упирается в щит на {s['x_dash']:.0f}), барьер {s['barrier']:3.0f} мм, "
              f"вдавливание щита {s['intrusion']:4.0f} мм, OLC {s['olc']:5.1f} g")
    Pr = crush_force(*R["rail"], s21, V=15.6)
    print(f"  лонжерон 2101 60×100×1,2: {Pr / 1000:.0f} кН при ударе против {crush_force(80, 140, pick['rail'], s0, V=15.6) / 1000:.0f} кН у нашего")
    out["ref2101"] = ref

    out.update({"pulses": pulses, "heavy": heavy, "light": light, "cb_stroke": cb_stroke,
                "pick": pick, "x_dash": fr0.x_dash, "x_eng": fr0.x_eng})
    dst = ROOT / "docs" / "assets" / "data" / "crash.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, default=float, separators=(",", ":")), encoding="utf-8")
    print(f"\nЗаписано: {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
