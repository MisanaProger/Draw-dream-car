"""Глава 3.6. Материалы и соединения.

1. Индексы материалов: что даёт прочность, а что — модуль упругости.
2. Материал каждой группы каркаса: толщина из условия удара (гл. 3.5), затем жёсткость
   балочной моделью МКЭ (гл. 3.4) и прочность «ямы 3g». Алюминий — через эквивалентную
   стальную стенку t·E_al/E_ст (у тонкой трубы A, I, J пропорциональны t).
3. Соединения: податливость фланцевого шва (точки или клей) в формуле Бредта.
4. Капот: жёсткость панели (гл. 3.2), масса под головой и HIC (гл. 3.5), вмятина.
5. Коррозия: цинк и сталь по скоростям ISO 9223; эталон 2101.

    python models/scripts/materials.py
"""
import contextlib
import io
import json
import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import structure as S  # noqa: E402
    import crash as C  # noqa: E402

MP = yaml.safe_load((ROOT / "models" / "project" / "materials.yaml").read_text(encoding="utf-8"))
SF_ = yaml.safe_load((ROOT / "models" / "project" / "surfaces.yaml").read_text(encoding="utf-8"))
REQ = {r["id"]: r for r in yaml.safe_load((ROOT / "models" / "project" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]}
SD = json.loads((ROOT / "docs" / "assets" / "data" / "structure.json").read_text(encoding="utf-8"))
CD = json.loads((ROOT / "docs" / "assets" / "data" / "crash.json").read_text(encoding="utf-8"))
MAT = MP["materials"]
E_ST, RHO_ST = S.E, S.RHO
V56 = 56 / 3.6
EXTRA = S.M["joints_extra"]
rect_orig = S.rect


def up(t, step=MP["gauge_step"]):
    return round(math.ceil(t / step - 1e-9) * step, 2)


# ---------------- 1. равнопрочные толщины ----------------
def crush_of(mat, b, h, t):
    m = MAT[mat]
    return C.crush_force(b, h, t, C.sigma0(m["sy"], m["su"]), V=V56 if m["rate"] else 0.0)


def b_eff(mat, b, t):
    """Работающая ширина сжатой полки тонкой стенки (Карман): 1,9·t·√(E/σт), не больше b."""
    m = MAT[mat]
    return min(b, 1.9 * t * math.sqrt(m["E"] / m["sy"]))


def mp_of(mat, b, h, t):
    """Несущий момент при изгибе по высоте h: растянутая полка и растянутая половина стенок — целиком,
    сжатая полка и сжатая половина стенок — работающей шириной (у стенки при изгибе kσ ≈ 23,9 вместо 4)."""
    m = MAT[mat]
    hw = (h - 2 * t) / 2
    bw = min(hw, 1.9 * t * math.sqrt(m["E"] / m["sy"]) * math.sqrt(23.9 / 4))
    Z = (b + b_eff(mat, b, t)) / 2 * t * (h - t) + 2 * (t * hw * hw / 2 + t * bw * (hw - bw / 2))
    return m["sy"] * Z


def t_equal(role, mat, b, h, ref):
    rm, rt = ref
    f = crush_of if role == "crush" else mp_of
    need = f(rm, b, h, rt)
    lo, hi = 0.3, 12.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if f(mat, b, h, mid) < need:
            lo = mid
        else:
            hi = mid
    return hi


# ---------------- 2. каркас из разных материалов ----------------
def base_state():
    st = {r["key"]: [MP["base_material"], r["b"], r["h"], r["t"]] for r in SD["decision"]["rows"]}
    st["front_rail"][3] = CD["pick"]["rail_r"]
    if CD["side_pick"] in ("hs_fc2", "hs_fc2_seat", "all"):
        st["floor_cross"][3] = 2.0
    if CD["side_pick"] in ("hs_sill2", "all"):
        st["sill"][3] = 2.0
    st["b_pillar"][0] = MP["pillar_material"]
    return st


def evaluate(st, full=False):
    secs = {g: (b, h, t * MAT[m]["E"] / E_ST) for g, (m, b, h, t) in st.items()}
    mdl = S.build(secs, SD["measures"])
    k = mdl.torsion()[0]
    _, by = mdl.mass()
    groups = {}
    for g, (m, b, h, t) in st.items():
        te = secs[g][2]
        groups[g] = by[g] * rect_orig(b, h, t)["A"] / rect_orig(b, h, te)["A"] * MAT[m]["rho"] / RHO_ST * (1 + EXTRA)
    sheet = mdl.sheet_kg
    mass = sum(groups.values()) + sheet
    cost = sum(groups[g] * MAT[st[g][0]]["cost"] for g in st) + sheet * MAT[MP["base_material"]]["cost"]
    res = {"k": k, "mass": mass, "groups": groups, "sheet": sheet, "cost": cost}
    if full:
        res["kb"] = mdl.bending()[0]
        sig = mdl.strength()
        sf = {}
        for g, (m, b, h, t) in st.items():
            te = secs[g][2]
            s_act = sig[g] * rect_orig(b, h, te)["A"] / rect_orig(b, h, t)["A"]
            sf[g] = MAT[m]["sy"] / s_act
        res["sf"] = sf
    return res


def variant_state(v):
    st = base_state()
    scale = v.get("sections", 1.0)
    mp = v["map"]
    if mp == "all_al":
        mp = {g: "AL6082" for g in st}
    for g, mat in mp.items():
        m0, b, h, t = st[g]
        b2, h2 = round(b * scale), round(h * scale)
        role = MP["roles"].get(g)
        if role:
            # условие удара: тот же уровень, что у материала и толщины главы 3.5 в исходном сечении
            rm, rt = role["ref"]
            f = crush_of if role["role"] == "crush" else mp_of
            need = f(rm, b, h, rt)
            lo, hi = 0.3, 12.0
            for _ in range(60):
                mid = (lo + hi) / 2
                if f(mat, b2, h2, mid) < need:
                    lo = mid
                else:
                    hi = mid
            t2 = hi
        else:
            # только жёсткость: та же E·t, при большем сечении — та же E·t·b³ (с запасом — потом добор)
            t2 = t * MAT[m0]["E"] / MAT[mat]["E"] / scale ** 3
        st[g] = [mat, b2, h2, up(max(t2, MAT[mat]["t_min"]))]
    return st


def repair(st, target, sf_min):
    """Добор жёсткости и прочности: шаг толщины с лучшим приростом на кг."""
    steps = []
    r = evaluate(st, full=True)
    while True:
        weak = [(s, g) for g, s in r["sf"].items() if s < sf_min]
        if weak:
            _, g = min(weak)
            st[g][3] = up(st[g][3] + MP["stiff_repair_step"])
            r = evaluate(st, full=True)
            steps.append(f"{g} +{MP['stiff_repair_step']} мм (прочность)")
            continue
        if r["k"] >= target:
            break
        best = None
        for g in st:
            s2 = {k: list(v) for k, v in st.items()}
            s2[g][3] = up(s2[g][3] + MP["stiff_repair_step"])
            r2 = evaluate(s2)
            eff = (r2["k"] - r["k"]) / max(r2["mass"] - r["mass"], 1e-3)
            if best is None or eff > best[0]:
                best = (eff, g, s2)
        _, g, st = best
        steps.append(f"{g} +{MP['stiff_repair_step']} мм (жёсткость)")
        r = evaluate(st, full=True)
    return st, r, steps


# ---------------- 3. швы ----------------
def seam_factor(b, h, t, ks, n=MP["seams"]["n"]):
    loop = 2 * ((b - t) + (h - t)) / t
    return loop / (loop + n * S.G / ks)


def rect_seamed(ks):
    def f(b, h, t):
        r = dict(rect_orig(b, h, t))
        r["J"] *= seam_factor(b, h, t, ks)
        return r
    return f


# ---------------- 4. капот ----------------
def radius(span, drop):
    return (span / 2) ** 2 / (2 * drop) + drop / 2


def panel_k(E, nu, t, rx, ry, a):
    reff = math.sqrt(rx * ry)
    k_shell = 4 * E * t ** 2 / (reff * math.sqrt(3 * (1 - nu ** 2)))
    D = E * t ** 3 / (12 * (1 - nu ** 2))
    return k_shell + D / (0.0116 * a ** 2)


def main():
    out = {}
    tgt = REQ["R-STR-01"]["target"]["value"] * 1000
    thr2 = REQ["R-STR-02"]["threshold"]["value"]
    tgt2 = REQ["R-STR-02"]["target"]["value"]
    sf_min = S.P["loads"]["sf_min"]

    print("=== 1. Материалы: что даёт прочность и что — модуль ===")
    print(f"  {'материал':<34} {'E, ГПа':>7} {'ρ':>5} {'σт':>5} {'σв':>5}   масса при равной: жёсткости  смятии  изгибе  €/кг")
    b0, h0 = 80, 140
    ref_t = 2.0
    idx = []
    for key, m in MAT.items():
        m_st = m["rho"] / RHO_ST
        stiff = E_ST / m["E"] * m_st
        cr = t_equal("crush", key, b0, h0, ("HSLA340", ref_t)) / ref_t * m_st if m["crush"] else None
        bd = t_equal("bend", key, b0, h0, ("HSLA340", ref_t)) / ref_t * m_st
        idx.append({"key": key, "name": m["name"], "E": m["E"] / 1000, "rho": m["rho"] * 1e6, "sy": m["sy"], "su": m["su"],
                    "stiff": stiff, "crush": cr, "bend": bd, "cost": m["cost"]})
        print(f"  {m['name']:<34} {m['E'] / 1000:7.0f} {m['rho'] * 1e6:5.2f} {m['sy']:5.0f} {m['su']:5.0f}   "
              f"{stiff:22.2f} {('  —  ' if cr is None else f'{cr:6.2f}'):>7} {bd:7.2f}  {m['cost']:4.1f}")
    print("  (масса детали той же формы относительно HSLA 340 2,0 мм, сечение 80×140; смятие — при 56 км/ч, сталь с поправкой на скорость, "
          "алюминий без неё; изгиб — с работающей шириной сжатой полки)")
    for key in MAT:
        for t_ in (1.0, 2.0):
            print(f"    {MAT[key]['name']:<34} t {t_:.1f}: работает {b_eff(key, 150, t_):5.0f} мм из 150 мм полки порога")
    out["beff_sill"] = {k: {str(t_): b_eff(k, 150, t_) for t_ in (1.0, 2.0)} for k in MAT}
    out["index"] = idx

    print("\n=== 2. Каркас: материал по группам, затем добор жёсткости МКЭ ===")
    rows = []
    vstates = {}
    for key, v in MP["variants"].items():
        st0 = variant_state(v)
        r0 = evaluate(st0, full=True)
        st, r, steps = repair({g: list(x) for g, x in st0.items()}, tgt, sf_min)
        vstates[key] = st
        dm = r["mass"] - (rows[0]["mass"] if rows else r["mass"])
        dc = r["cost"] - (rows[0]["cost"] if rows else r["cost"])
        pv = next((x for x in rows if x["key"] == v.get("prev")), None)
        mdm = r["mass"] - pv["mass"] if pv else 0.0
        mdc = r["cost"] - pv["cost"] if pv else 0.0
        row = {"key": key, "name": v["name"], "k0": r0["k"], "mass0": r0["mass"], "k": r["k"], "kb": r["kb"], "mass": r["mass"],
               "cost": r["cost"], "dm": dm, "dc": dc, "prev": v.get("prev"), "mdm": mdm, "mdc": mdc,
               "eur_per_kg": (mdc / -mdm) if mdm < -0.5 else None, "steps": len(steps),
               "sf_min": min(r["sf"].values()),
               "groups": [{"key": g, "name": S.P["groups"][g]["name"], "mat": st[g][0], "b": st[g][1], "h": st[g][2], "t": st[g][3],
                           "kg": r["groups"][g]} for g in st],
               "sheet": r["sheet"]}
        rows.append(row)
        add = f", добор {len(steps)} шаг(ов) по 0,1 мм" if steps else ""
        print(f"  {v['name']:<48} до добора {r0['k'] / 1000:5.1f} кН·м/°, {r0['mass']:5.0f} кг → "
              f"{r['k'] / 1000:5.1f} кН·м/°, изгиб {r['kb'] / 1000:4.1f} кН/мм, {r['mass']:5.0f} кг ({dm:+5.1f}), "
              f"детали {r['cost']:5.0f} € ({dc:+4.0f}){add}")
        if row["eur_per_kg"]:
            print(f"      к варианту «{pv['key']}»: {mdm:+.1f} кг, {mdc:+.0f} € → {row['eur_per_kg']:.1f} € за кг облегчения; "
                  f"минимальный запас «ямы 3g» {row['sf_min']:.1f}")
    out["variants"] = rows

    print("\n  толщины по вариантам, мм (материал: H — HSLA 340, D — DP800, P — 22MnB5, A — алюминий):")
    short = {"HSLA340": "H", "DP800": "D", "PHS1500": "P", "AL6082": "A"}
    keys = list(MP["variants"])
    print("  " + f"{'группа':<36}" + "".join(f"{k:>10}" for k in keys))
    for g in vstates["base"]:
        cells = "".join(f"{short[vstates[k][g][0]] + ' ' + format(vstates[k][g][3], '.1f'):>10}" for k in keys)
        print(f"  {S.P['groups'][g]['name']:<36}{cells}")

    # выбор: идём по цепочке, пока следующий шаг не дороже предела € за кг и вариант держит жёсткость
    lim = MP["eur_limit"]
    acc = [r_ for r_ in rows if r_["k"] >= tgt and (r_["prev"] is None or (r_["eur_per_kg"] is not None and r_["eur_per_kg"] <= lim))]
    pick = min(acc, key=lambda r_: r_["mass"])
    out["eur_limit"] = lim
    out["eur_limit_ev"] = MP["eur_limit_ev"]
    out["pick"] = pick["key"]
    print(f"\n  выбор: {pick['name']} — {pick['mass']:.0f} кг при пороге {thr2} и цели {tgt2} кг; "
          f"{pick['k'] / 1000:.1f} кН·м/°, изгиб {pick['kb'] / 1000:.1f} кН/мм (гл. 3.4: {SD['decision']['kb'] / 1000:.1f}), "
          f"детали {pick['dc']:+.0f} € к стали HSLA; предел {lim:.0f} € за кг")

    print("\n=== 3. Соединения: шов в замкнутом сечении из двух штамповок ===")
    sm = MP["seams"]
    b, h, t = sm["rail_check"]
    ad = sm["adhesive"]
    k_ad = ad["G"] * ad["w"] / ad["t"]
    seam_rows = []
    print(f"  лонжерон {b}×{h}×{t}: контур Бредта ∮ds/t = {2 * ((b - t) + (h - t)) / t:.0f}; шов добавляет n·G/k_s")
    for kw in sm["spot_k_scan"]:
        for p in sm["pitch"]:
            ks = kw / p
            seam_rows.append({"kind": "spot", "kw": kw, "pitch": p, "ks": ks, "J": seam_factor(b, h, t, ks)})
            print(f"  точки {kw / 1000:4.0f} кН/мм, шаг {p:3d} мм: k_s = {ks:6.0f} МПа → J × {seam_factor(b, h, t, ks):.2f}")
    print(f"  клей G {ad['G']} МПа, шов {ad['w']}×{ad['t']} мм: k_s = {k_ad:6.0f} МПа → J × {seam_factor(b, h, t, k_ad):.2f}")
    out["seam_rail"] = {"rows": seam_rows, "k_ad": k_ad, "J_ad": seam_factor(b, h, t, k_ad)}
    # весь каркас: штампованные сечения на точках или на точках с клеем
    st = vstates[pick["key"]]
    full = []
    for label, ks in (("трубы без шва (как в гл. 3.4)", None),
                      ("точки 20 кН/мм, шаг 25 мм", sm["spot_k"] / 25),
                      ("точки 20 кН/мм, шаг 40 мм", sm["spot_k"] / 40),
                      ("точки 20 кН/мм, шаг 60 мм", sm["spot_k"] / 60),
                      ("точки шаг 40 мм + клей", sm["spot_k"] / 40 + k_ad)):
        S.rect = rect_seamed(ks) if ks else rect_orig
        r = evaluate(st)
        full.append({"label": label, "k": r["k"]})
        print(f"  каркас «{pick['key']}», {label:<30}: {r['k'] / 1000:5.1f} кН·м/°")
    S.rect = rect_orig
    out["seam_frame"] = full
    # длина швов: два фланца на каждый стержень каркаса (верхняя оценка — часть стержней можно сделать профилем без шва)
    mdl = S.build({g: (b_, h_, t_) for g, (_, b_, h_, t_) in st.items()}, SD["measures"])
    import numpy as np
    L_tot = sum(float(np.linalg.norm(mdl.coords[j] - mdl.coords[i])) for _, (i, j), _, _ in mdl.elems)
    seam_m = L_tot * sm["n"] / 1000
    n_spots = seam_m * 1000 / 40
    out["seam_len"] = {"members_m": L_tot / 1000, "seam_m": seam_m, "spots": n_spots}
    print(f"  стержней в каркасе {L_tot / 1000:.0f} м → швов до {seam_m:.0f} м: около {n_spots:.0f} точек при шаге 40 мм и столько же метров клея")
    th = MP["thermal"]
    dL = (th["alpha_al"] - th["alpha_steel"]) * th["dT"] * th["L"]
    out["thermal_dL"] = dL
    print(f"  сталь + алюминий в печи окраски: разница удлинений {dL:.2f} мм на {th['L']} мм при нагреве на {th['dT']} °C")

    print("\n=== 4. Капот: жёсткость, масса под головой, HIC ===")
    hd = MP["hood"]
    cr = SF_["crowns"]["hood"]
    rx, ry = radius(cr["span_x"], cr["drop_x"]), radius(cr["span_y"], cr["drop_y"])
    a = min(cr["span_x"], cr["span_y"])
    pc = C.P["pedestrian"]
    dec = pc["decision"]
    hood = []
    st_ref = hd["options"]["steel"]
    for key, o in hd["options"].items():
        k = panel_k(o["E"], o["nu"], o["t"], rx, ry, a)
        kgm2 = o["rho"] * o["t"] + o["inner_rho"] * o["inner_t"] * o["inner_fill"]
        m_eff = hd["load_area_m2"] * kgm2
        cfg = {**pc, "hood_mass": m_eff}
        hic = {nm: C.head_impact(mh, pc["v"], dec["plateau"], cfg) for nm, mh in pc["heads"].items()}
        dent = (o["sy"] * o["t"] ** 2) / (st_ref["sy"] * st_ref["t"] ** 2) if o["sy"] else None
        mass = kgm2 * hd["area_m2"]
        row = {"key": key, "name": o["name"], "k": k, "kgm2": kgm2, "m_eff": m_eff, "mass": mass, "cost": mass * o["cost"],
               "dent": dent, "hic_adult": hic["adult"]["hic"], "hic_child": hic["child"]["hic"],
               "bottom": hic["adult"]["bottom"] or hic["child"]["bottom"]}
        hood.append(row)
        print(f"  {o['name']:<38} {k:5.1f} Н/мм, {kgm2:4.1f} кг/м², капот {mass:4.1f} кг, под головой {m_eff:4.2f} кг → "
              f"HIC взрослый {row['hic_adult']:5.0f}, детский {row['hic_child']:5.0f}"
              f"{', пробой' if row['bottom'] else ''}; вмятина σт·t² {('—' if dent is None else f'{dent:.2f}')}")
    out["hood"] = hood
    # проверка на бенчмарке: алюминий той же жёсткости, что сталь 0,7
    k_st = panel_k(st_ref["E"], st_ref["nu"], st_ref["t"], rx, ry, a)
    al = hd["options"]["al"]
    lo, hi = 0.3, 3.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if panel_k(al["E"], al["nu"], mid, rx, ry, a) < k_st:
            lo = mid
        else:
            hi = mid
    sav = 1 - (al["rho"] * hi) / (st_ref["rho"] * st_ref["t"])
    out["hood_bench"] = {"t_al": hi, "saving": sav, "bench": hd["benchmark_saving"]}
    print(f"  алюминий той же жёсткости, что сталь 0,7 мм: {hi:.2f} мм, наружная панель легче на {sav * 100:.0f} % "
          f"(бенчмарк капотов: около {hd['benchmark_saving'] * 100:.0f} %)")

    print("\n=== 5. Коррозия: скорости первого года по ISO 9223 ===")
    co = MP["corrosion"]
    corr = {}
    for cat in ("C3", "C4", "C5", "CX"):
        zlo, zhi = co["zinc"][cat]
        slo, shi = co["steel"][cat]
        z = {c: (th_ / zhi, th_ / zlo) for c, th_ in co["coatings"].items()}
        s = (co["ref_2101_sheet"] * 1000 / shi, co["ref_2101_sheet"] * 1000 / slo)
        corr[cat] = {"zinc": z, "steel_2101": s}
        print(f"  {cat}: цинк Z100 (7 мкм) {z['Z100'][0]:5.1f}–{z['Z100'][1]:5.1f} лет, Z140 (10 мкм) {z['Z140'][0]:5.1f}–{z['Z140'][1]:5.1f} лет; "
              f"голая сталь {co['ref_2101_sheet']} мм с одной стороны: {s[0]:5.1f}–{s[1]:5.1f} лет")
    out["corrosion"] = corr
    yrs_taxi = co["life_km"] / co["taxi_km_year"]
    yrs_priv = co["life_km"] / co["private_km_year"]
    out["life_years"] = {"taxi": yrs_taxi, "private": yrs_priv}
    print(f"  300 000 км (R-DUR-01): такси {yrs_taxi:.0f} лет, личная машина {yrs_priv:.0f} лет — коррозия считает годы, а не километры")

    path = ROOT / "docs" / "assets" / "data" / "materials.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
