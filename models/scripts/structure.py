"""Глава 3.4. Силовая структура: балочная модель каркаса методом конечных элементов.

Каркас — стержни из прямоугольных труб (12 степеней свободы на стержень), узлы с податливостью,
вклеенные стёкла — панели на сдвиг (две диагонали эквивалентной жёсткости).
Нагрузки: кручение (стенд: зад закреплён, на передние стаканы — пара сил), изгиб, «яма 3g».
Оптимизатор подбирает толщины стенок под цель R-STR-01 при наименьшей массе.

    python models/scripts/structure.py
"""
import contextlib
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import sketch as SK  # noqa: E402

P = yaml.safe_load((ROOT / "models" / "project" / "structure.yaml").read_text(encoding="utf-8"))
REQ = {r["id"]: r for r in yaml.safe_load((ROOT / "models" / "project" / "requirements.yaml").read_text(encoding="utf-8"))["requirements"]}
SYS = yaml.safe_load((ROOT / "models" / "project" / "systems.yaml").read_text(encoding="utf-8"))["systems"]
M = P["material"]
E, G, RHO = M["E"], M["G"], M["rho"]


# ---------------- сечения ----------------
def rect(b, h, t):
    """Тонкостенная прямоугольная труба: A, Iy (изгиб по h), Iz (по b), J (Бредт), Wy, Wz."""
    bi, hi = b - 2 * t, h - 2 * t
    A = b * h - bi * hi
    Iy = (b * h ** 3 - bi * hi ** 3) / 12
    Iz = (h * b ** 3 - hi * bi ** 3) / 12
    Am = (b - t) * (h - t)
    J = 4 * Am ** 2 * t / (2 * ((b - t) + (h - t)))
    return {"A": A, "Iy": Iy, "Iz": Iz, "J": J, "Wy": Iy / (h / 2), "Wz": Iz / (b / 2)}


# ---------------- геометрия ----------------
def geometry(scale=None):
    """Узлы (имя → x, y, z) и стержни (a, b, группа) каркаса. Левая сторона — суффикс L, правая — R."""
    s = dict(SK.build())
    sj = json.loads((ROOT / "docs" / "assets" / "data" / "sketch.json").read_text(encoding="utf-8"))
    s.update({k: sj[k] for k in ("x_front_h", "wb")})
    pts = s["pts"]
    roof = max(p[1] for p in pts)
    g = P["geometry"]
    xB = s["x_front_h"] + g["b_pillar_x_from_front_h"]
    x_cowl, x_hdr, x_rhd, x_deck = s["x_cowl"], s["x_header"], s["x_roof_end"], s["x_deck"]
    rz = roof - g["roof_rail_drop"]
    sy, sz = g["sill"]["y"], g["sill"]["z"]
    fr, rr = g["front_rail"], g["rear_rail"]
    xs_end = g["rear_sill_end_x"]
    half = {
        "bf": (g["bumper_x"]["front"], fr["y"], fr["z_front"]),
        "fr0": (0, fr["y"], fr["z_front"]),
        "fr1": (x_cowl + 50, fr["y"], fr["z_floor"]),
        "ap0": (g["apron_front"]["x"], g["apron_front"]["y"], g["apron_front"]["z"]),
        "tw": (0, g["tower"]["y"], g["tower"]["z"]),
        "hp0": (x_cowl + 50, sy, sz),
        "hp1": (x_cowl + 50, g["hinge_top"]["y"], g["hinge_top"]["z"]),
        "hdr": (x_hdr, g["roof_rail_y"]["front"], rz),
        "s13": (g["floor_cross_x"][0], sy, sz),
        "bp0": (xB, sy, sz),
        "bp1": (xB, g["belt_y"], g["belt_z"]),
        "bp2": (xB, g["roof_rail_y"]["b"], rz + 10),
        "cp0": (xs_end, sy, sz),
        "cp1": (xs_end + 30, g["belt_y"], g["belt_z"]),
        "rhd": (x_rhd, g["roof_rail_y"]["rear"], rz - 20),
        "qb": (x_deck - 100, g["quarter_y"], 1060),
        "qe": (g["rear_end"]["x"], g["rear_end"]["y"], g["rear_end"]["z"]),
        "rr0": (xs_end, rr["y"], sz),
        "rs": (s["wb"], rr["y"], rr["z"]),
        "wh": (s["wb"], g["wheelhouse"]["y"], g["wheelhouse"]["z"]),
        "rr2": (g["bulkhead_x"], rr["y"], rr["z"]),
        "rb": (g["bumper_x"]["rear"], rr["y"], rr["z"]),
    }
    nodes = {}
    for k, (x, y, z) in half.items():
        if scale:
            x, y, z = x * scale["x"], y * scale["y"], z * scale["z"]
        nodes[k + "L"] = np.array([x, -y, z], float)
        nodes[k + "R"] = np.array([x, y, z], float)
    side = [
        ("hp0", "s13", "sill"), ("s13", "bp0", "sill"), ("bp0", "cp0", "sill"),
        ("hp0", "hp1", "a_low"), ("hp1", "hdr", "a_up"),
        ("hdr", "bp2", "roof_rail"), ("bp2", "rhd", "roof_rail"),
        ("bp0", "bp1", "b_pillar"), ("bp1", "bp2", "b_pillar"),
        ("cp0", "cp1", "c_pillar"), ("cp1", "rhd", "c_pillar"), ("rhd", "qb", "c_pillar"),
        ("cp1", "qb", "quarter"), ("qb", "qe", "quarter"), ("qe", "rb", "quarter"),
        ("rr0", "rs", "rear_rail"), ("rs", "rr2", "rear_rail"), ("rr2", "rb", "rear_rail"),
        ("rs", "wh", "wheelhouse"), ("wh", "cp1", "wheelhouse"), ("wh", "qb", "wheelhouse"),
        ("rr2", "qb", "bulkhead"),
        ("bf", "fr0", "front_rail"), ("fr0", "fr1", "front_rail"),
        ("fr0", "tw", "tower"), ("ap0", "tw", "apron"), ("tw", "hp1", "apron"),
        ("bf", "ap0", "front_end"),
        ("fr1", "hp0", "floor_cross"), ("rr0", "cp0", "floor_cross"),
    ]
    cross = [
        ("bf", "bumper"), ("rb", "bumper"), ("ap0", "front_end"), ("hp1", "cowl"),
        ("hdr", "header"), ("bp2", "roof_bow"), ("rhd", "header"),
        ("qb", "bulkhead"), ("rr2", "bulkhead"), ("qe", "rear_end"),
        ("fr1", "floor_cross"), ("s13", "floor_cross"), ("bp0", "floor_cross"), ("rr0", "floor_cross"), ("rs", "floor_cross"),
    ]
    members = []
    for a, b, gr in side:
        for sd in "LR":
            members.append((a + sd, b + sd, gr))
    for a, gr in cross:
        members.append((a + "L", a + "R", gr))
    panels = {
        "windscreen": ["hp1L", "hp1R", "hdrR", "hdrL"],
        "backlight": ["rhdL", "rhdR", "qbR", "qbL"],
    }
    # панели, которые у несущего кузова сварены из стали (для эталона 2101 и варианта «композитная крыша»)
    sheet = {
        "roof_f": ["hdrL", "hdrR", "bp2R", "bp2L"], "roof_r": ["bp2L", "bp2R", "rhdR", "rhdL"],
        "floor_1": ["hp0L", "hp0R", "s13R", "s13L"], "floor_2": ["s13L", "s13R", "bp0R", "bp0L"],
        "floor_3": ["bp0L", "bp0R", "cp0R", "cp0L"],
        "firewall": ["fr1L", "fr1R", "hp1R", "hp1L"], "shelf": ["rr2L", "rr2R", "qbR", "qbL"],
    }
    for sd in "LR":
        sheet["apron_" + sd] = [f"tw{sd}", f"hp1{sd}", f"fr1{sd}", f"fr0{sd}"]
        sheet["quarter_" + sd] = [f"cp0{sd}", f"cp1{sd}", f"qb{sd}", f"rr2{sd}"]
    return nodes, members, panels, sheet, {"xB": xB, "x_cowl": x_cowl, "roof": roof}


# ---------------- конечные элементы ----------------
def beam_k(L, sec):
    A, Iy, Iz, J = sec["A"], sec["Iy"], sec["Iz"], sec["J"]
    k = np.zeros((12, 12))
    ea, gj = E * A / L, G * J / L
    k[0, 0] = k[6, 6] = ea; k[0, 6] = k[6, 0] = -ea
    k[3, 3] = k[9, 9] = gj; k[3, 9] = k[9, 3] = -gj
    # изгиб в плоскости xy (вокруг z): v — 1, 7; θz — 5, 11
    for (v1, t1, v2, t2, I) in ((1, 5, 7, 11, Iz), (2, 4, 8, 10, Iy)):
        s = -1 if v1 == 2 else 1      # знак связи w–θy
        c1, c2, c3, c4 = 12 * E * I / L ** 3, 6 * E * I / L ** 2, 4 * E * I / L, 2 * E * I / L
        idx = [v1, t1, v2, t2]
        m = np.array([[c1, s * c2, -c1, s * c2], [s * c2, c3, -s * c2, c4], [-c1, -s * c2, c1, -s * c2], [s * c2, c4, -s * c2, c3]])
        for i in range(4):
            for j in range(4):
                k[idx[i], idx[j]] = m[i, j]
    return k


def frame_T(p1, p2):
    ex = (p2 - p1) / np.linalg.norm(p2 - p1)
    ref = np.array([0, 0, 1.0]) if abs(ex[2]) < 0.9 else np.array([1.0, 0, 0])
    ez = ref - ex * (ref @ ex)
    ez /= np.linalg.norm(ez)
    ey = np.cross(ez, ex)
    R = np.vstack([ex, ey, ez])
    T = np.zeros((12, 12))
    for i in range(4):
        T[3 * i:3 * i + 3, 3 * i:3 * i + 3] = R
    return T, R


def panel_EA(pts, Gt):
    """Панель на сдвиг → две диагонали: EA = G·t·d³/(2ab) для прямоугольника a × b (берём средние стороны)."""
    p = [np.asarray(q) for q in pts]
    a = (np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[3])) / 2
    b = (np.linalg.norm(p[3] - p[0]) + np.linalg.norm(p[2] - p[1])) / 2
    d = math.hypot(a, b)
    return Gt * d ** 3 / (2 * a * b), a, b


def glass_Gt():
    gl = P["glass"]
    kb = gl["G_bond"] * gl["bead_w"] / gl["bead_t"]          # Н/мм на мм шва
    return kb, gl["G_glass"] * gl["t_glass"]


def glass_panel_Gt(a, b):
    kb, gt_glass = glass_Gt()
    gt_bond = kb / (2 * (1 / a + 1 / b))                       # проскальзывание по шву со всех 4 сторон
    return 1 / (1 / gt_bond + 1 / gt_glass), gt_bond


class Model:
    def __init__(self, sections, alpha, glass=True, sheets=(), scale=None, drop=()):
        """sheets — список (имя четырёхугольника, G·t в Н/мм, масса листа: True/False)."""
        nodes, members, panels, sheet, info = geometry(scale)
        members = [m for m in members if m[2] not in drop]
        self.info = info
        self.nodes = nodes
        self.members = members
        self.sections = sections
        deg = {}
        for a, b, _ in members:
            deg[a] = deg.get(a, 0) + 1
            deg[b] = deg.get(b, 0) + 1
        names = list(nodes)
        self.idx = {n: i for i, n in enumerate(names)}
        coords = [nodes[n] for n in names]
        self.elems = []      # (тип, узлы, ...)
        springs = []
        for mi, (a, b, gr) in enumerate(members):
            ends = []
            for n in (a, b):
                if alpha and deg[n] >= 3:
                    k = len(coords)
                    coords.append(nodes[n])
                    b_, h_, t_ = sections[gr]
                    sc = rect(b_, h_, t_)
                    springs.append((self.idx[n], k, E * math.sqrt(sc["Iy"] * sc["Iz"]) / (alpha * max(b_, h_))))
                    ends.append(k)
                else:
                    ends.append(self.idx[n])
            self.elems.append(("beam", ends, gr, mi))
        self.coords = np.array(coords)
        self.springs = springs
        self.truss = []
        if glass:
            for nm, quad in panels.items():
                pts = [nodes[q] for q in quad]
                a = (np.linalg.norm(pts[1] - pts[0]) + np.linalg.norm(pts[2] - pts[3])) / 2
                b_ = (np.linalg.norm(pts[3] - pts[0]) + np.linalg.norm(pts[2] - pts[1])) / 2
                gt, _ = glass_panel_Gt(a, b_)
                ea, _, _ = panel_EA(pts, gt)
                for i, j in ((0, 2), (1, 3)):
                    self.truss.append((self.idx[quad[i]], self.idx[quad[j]], ea, nm))
        self.sheet_kg = 0.0
        for nm, gt, heavy in sheets:
            quad = sheet[nm]
            pts = [nodes[q] for q in quad]
            ea, a, b_ = panel_EA(pts, gt)
            if heavy:
                self.sheet_kg += a * b_ * P["sheet"]["t"] * RHO
            for i, j in ((0, 2), (1, 3)):
                self.truss.append((self.idx[quad[i]], self.idx[quad[j]], ea, nm))
        self.n = len(self.coords)

    def mass(self):
        tot, by = 0.0, {}
        for _, (i, j), gr, _ in self.elems:
            L = np.linalg.norm(self.coords[j] - self.coords[i])
            m = rect(*self.sections[gr])["A"] * L * RHO
            by[gr] = by.get(gr, 0) + m
            tot += m
        if self.sheet_kg:
            by["sheet"] = self.sheet_kg / (1 + M["joints_extra"])
        return tot * (1 + M["joints_extra"]) + self.sheet_kg, by

    def assemble(self):
        rows, cols, vals = [], [], []

        def add(dofs, k):
            for a in range(len(dofs)):
                for b in range(len(dofs)):
                    if k[a, b] != 0:
                        rows.append(dofs[a]); cols.append(dofs[b]); vals.append(k[a, b])
        self.Ke = []
        for _, (i, j), gr, _ in self.elems:
            p1, p2 = self.coords[i], self.coords[j]
            L = np.linalg.norm(p2 - p1)
            sec = rect(*self.sections[gr])
            T, _ = frame_T(p1, p2)
            kl = beam_k(L, sec)
            kg = T.T @ kl @ T
            dofs = list(range(6 * i, 6 * i + 6)) + list(range(6 * j, 6 * j + 6))
            self.Ke.append((dofs, kg, T, kl, sec))
            add(dofs, kg)
        kt = 1e8
        for i, j, kr in self.springs:
            for d in range(6):
                kk = kt if d < 3 else kr
                add([6 * i + d, 6 * j + d], np.array([[kk, -kk], [-kk, kk]]))
        self.Kt = []
        for i, j, ea, nm in self.truss:
            p1, p2 = self.coords[i], self.coords[j]
            L = np.linalg.norm(p2 - p1)
            e = (p2 - p1) / L
            k3 = ea / L * np.outer(e, e)
            k6 = np.block([[k3, -k3], [-k3, k3]])
            dofs = list(range(6 * i, 6 * i + 3)) + list(range(6 * j, 6 * j + 3))
            self.Kt.append((dofs, k6, nm))
            add(dofs, k6)
        N = 6 * self.n
        return sp.csr_matrix((vals, (rows, cols)), shape=(N, N))

    def solve(self, F, fixed):
        K = self.assemble()
        N = 6 * self.n
        free = np.setdiff1d(np.arange(N), np.array(sorted(fixed)))
        u = np.zeros(N)
        u[free] = spl.spsolve(K[free][:, free].tocsc(), F[free])
        return u

    def dof(self, name, d):
        return 6 * self.idx[name] + d

    # ---- нагрузки ----
    def torsion(self, F0=None):
        F0 = F0 or P["loads"]["torsion_F"]
        F = np.zeros(6 * self.n)
        F[self.dof("twL", 2)] = -F0
        F[self.dof("twR", 2)] = F0
        fixed = [self.dof("rsL", d) for d in range(3)] + [self.dof("rsR", d) for d in range(3)]
        u = self.solve(F, fixed)
        yL, yR = self.nodes["twL"][1], self.nodes["twR"][1]
        th = (u[self.dof("twR", 2)] - u[self.dof("twL", 2)]) / (yR - yL)
        T = F0 * (yR - yL) / 1000            # Н·м
        return T / math.degrees(th), u

    def bending(self, F0=None):
        F0 = F0 or P["loads"]["bending_F"]
        F = np.zeros(6 * self.n)
        for n in ("s13L", "s13R", "cp0L", "cp0R"):
            F[self.dof(n, 2)] = -F0 / 4
        fixed = [self.dof(n, 2) for n in ("twL", "twR", "rsL", "rsR")] + [self.dof("rsL", 0), self.dof("rsL", 1),
                                                                         self.dof("rsR", 0), self.dof("twL", 1)]
        u = self.solve(F, fixed)
        w = -min(u[self.dof(n, 2)] for n in ("s13L", "s13R", "bp0L", "bp0R", "cp0L", "cp0R"))
        return F0 / w, u

    def strength(self):
        L_ = P["loads"]
        W = L_["strength_mass"] * 9.81 * L_["strength_g"]
        sp_ = L_["strength_split"]
        F = np.zeros(6 * self.n)
        zones = {"front": ["fr0L", "fr0R", "twL", "twR"], "cabin": ["s13L", "s13R", "bp0L", "bp0R", "cp0L", "cp0R", "hp0L", "hp0R"],
                 "rear": ["rr2L", "rr2R", "rsL", "rsR"]}
        for z, ns in zones.items():
            for n in ns:
                F[self.dof(n, 2)] -= W * sp_[z] / len(ns)
        fixed = [self.dof(n, 2) for n in ("twL", "twR", "rsL", "rsR")] + [self.dof("rsL", 0), self.dof("rsL", 1),
                                                                         self.dof("rsR", 0), self.dof("twL", 1)]
        u = self.solve(F, fixed)
        worst = {}
        for (dofs, kg, T, kl, sec), (_, _, gr, _) in zip(self.Ke, self.elems):
            f = kl @ (T @ u[dofs])
            N_ = abs(f[0])
            sig = 0
            for end in (0, 6):
                My, Mz = abs(f[end + 4]), abs(f[end + 5])
                sig = max(sig, N_ / sec["A"] + My / sec["Wy"] + Mz / sec["Wz"])
            worst[gr] = max(worst.get(gr, 0), sig)
        return worst

    def energy(self, u):
        """Энергия деформации по группам (доли) — где «работает» жёсткость."""
        en = {}
        for (dofs, kg, *_), (_, _, gr, _) in zip(self.Ke, self.elems):
            ue = u[dofs]
            en[gr] = en.get(gr, 0) + 0.5 * ue @ kg @ ue
        js = 0.0
        for i, j, kr in self.springs:
            d = u[6 * j + 3:6 * j + 6] - u[6 * i + 3:6 * i + 6]
            js += 0.5 * kr * d @ d
        en["joints"] = js
        for dofs, k6, nm in self.Kt:
            ue = u[dofs]
            key = "glass" if nm in ("windscreen", "backlight") else "sheet"
            en[key] = en.get(key, 0) + 0.5 * ue @ k6 @ ue
        tot = sum(en.values())
        return {k: v / tot for k, v in en.items()}


def secs_from(state):
    """state: группа → толщина или (b, h, t)."""
    return {g: (tuple(state[g]) if isinstance(state[g], (tuple, list)) else (v["b"], v["h"], state[g])) for g, v in P["groups"].items()}


# ---------------- проверка решателя ----------------
def self_test():
    """Консоль из одной трубы: прогиб и закрутка против формул сопромата."""
    b, h, t, L, F, Tq = 60, 100, 2.0, 1000.0, 1000.0, 1.0e6
    sec = rect(b, h, t)
    p1, p2 = np.zeros(3), np.array([L, 0, 0])
    T, _ = frame_T(p1, p2)
    kg = T.T @ beam_k(L, sec) @ T
    free = list(range(6, 12))
    Kf = kg[np.ix_(free, free)]
    f = np.zeros(6); f[2] = F; f[3] = Tq
    u = np.linalg.solve(Kf, f)
    w_fe, w_th = u[2], F * L ** 3 / (3 * E * sec["Iy"])
    tw_fe, tw_th = u[3], Tq * L / (G * sec["J"])
    return {"w_fe": w_fe, "w_th": w_th, "tw_fe": tw_fe, "tw_th": tw_th}


# ---------------- меры и оптимизация ----------------
def sheets_for(measures):
    """Список панелей на сдвиг для набора мер."""
    out = []
    steel = G * P["sheet"]["t"] * P["sheet"]["eff"]
    nodes, _, _, sheet, _ = geometry()
    for key in measures:
        ms = P["measures"][key]
        for q in ms["quads"]:
            if ms.get("bonded"):
                pts = [nodes[n] for n in sheet[q]]
                a = (np.linalg.norm(pts[1] - pts[0]) + np.linalg.norm(pts[2] - pts[3])) / 2
                b = (np.linalg.norm(pts[3] - pts[0]) + np.linalg.norm(pts[2] - pts[1])) / 2
                gt, _ = glass_panel_Gt(a, b)
                out.append((q, gt, False))
            else:
                out.append((q, steel, True))
    return out


def build(t_map, measures, alpha=None, **kw):
    return Model(secs_from(t_map), P["joint_alpha"] if alpha is None else alpha, sheets=sheets_for(measures), **kw)


def optimize(target):
    """Жадный подбор: на каждом шаге — шаг толщины, сечение побольше или мера с наибольшим приростом жёсткости на кг."""
    gauges = P["gauges"]
    st = {g: (v["b"], v["h"], v["t_min"]) for g, v in P["groups"].items()}
    meas = []
    m = build(st, meas)
    k, mass = m.torsion()[0], m.mass()[0]
    hist = [{"step": 0, "what": "минимальные толщины, без панелей", "k": k, "mass": mass}]
    while k < target * (1 + P["target_margin"]):
        best = None
        cands = []
        for gr, (b, h, t) in st.items():
            v = P["groups"][gr]
            i = gauges.index(t)
            if i + 1 < len(gauges):
                ss = dict(st); ss[gr] = (b, h, gauges[i + 1])
                cands.append((f"{v['name']}: стенка {gauges[i + 1]:.1f} мм", ss, meas))
            if "alt" in v and (b, h) == (v["b"], v["h"]):
                ss = dict(st); ss[gr] = (*v["alt"], t)
                cands.append((f"{v['name']}: сечение {v['alt'][0]}×{v['alt'][1]}", ss, meas))
        for ms in P["measures"]:
            if ms not in meas:
                cands.append((P["measures"][ms]["name"], st, meas + [ms]))
        for what, ss, mm in cands:
            mdl = build(ss, mm)
            k2, m2 = mdl.torsion()[0], mdl.mass()[0]
            eff = (k2 - k) / max(m2 - mass, 0.05)
            if best is None or eff > best[0]:
                best = (eff, what, ss, mm, k2, m2)
        if best is None:
            break
        _, what, st, meas, k, mass = best
        hist.append({"step": len(hist), "what": what, "k": k, "mass": mass, "eff": best[0]})
    while True:
        stg = build(st, meas).strength()
        bad = [(s_, g) for g, s_ in stg.items() if M["yield"] / s_ < P["loads"]["sf_min"]]
        if not bad:
            break
        _, gr = max(bad)
        b, h, t = st[gr]
        i = gauges.index(t)
        if i + 1 >= len(gauges):
            break
        st = dict(st); st[gr] = (b, h, gauges[i + 1])
        mdl = build(st, meas)
        hist.append({"step": len(hist), "what": f"{P['groups'][gr]['name']}: стенка {gauges[i + 1]:.1f} мм (прочность)",
                     "k": mdl.torsion()[0], "mass": mdl.mass()[0]})
    return st, meas, hist


def main():
    tgt = REQ["R-STR-01"]["target"]["value"] * 1000
    thr = REQ["R-STR-01"]["threshold"]["value"] * 1000
    G_ = P["groups"]
    out = {}

    print("=== 1. Проверка решателя: консоль 60×100×2 мм, 1 м ===")
    st = self_test()
    print(f"  прогиб от 1 кН: МКЭ {st['w_fe']:.4f} мм, формула PL³/3EI {st['w_th']:.4f} мм")
    print(f"  закрутка от 1 кН·м: МКЭ {st['tw_fe']:.6f} рад, формула TL/GJ {st['tw_th']:.6f} рад")
    out["selftest"] = st

    print("\n=== 2. Вклеенное стекло как панель на сдвиг ===")
    kb, gt_glass = glass_Gt()
    nodes, _, panels, _, _ = geometry()
    gl_rows = []
    for nm, quad in panels.items():
        pts = [nodes[q] for q in quad]
        a = (np.linalg.norm(pts[1] - pts[0]) + np.linalg.norm(pts[2] - pts[3])) / 2
        b = (np.linalg.norm(pts[3] - pts[0]) + np.linalg.norm(pts[2] - pts[1])) / 2
        gt, gt_bond = glass_panel_Gt(a, b)
        print(f"  {nm:<11} {a:5.0f} × {b:4.0f} мм: шов {kb:.1f} Н/мм², G·t шва {gt_bond:6.0f} Н/мм, стекла {gt_glass:6.0f} → {gt:6.0f} Н/мм")
        gl_rows.append({"name": nm, "a": a, "b": b, "gt": gt, "gt_bond": gt_bond})
    out["glass"] = {"kb": kb, "gt_glass": gt_glass, "panels": gl_rows}

    print("\n=== 3. Голый каркас: сечения из компоновки, без панелей ===")
    NAMES = {**{g: v["name"] for g, v in G_.items()}, "joints": "податливость узлов", "glass": "стёкла (клеевой шов)",
             "sheet": "стальные листы (панели на сдвиг)"}
    t0 = {g: v["t"] for g, v in G_.items()}
    m0 = build(t0, [])
    k0, u0 = m0.torsion()
    mass0, by0 = m0.mass()
    kb0, _ = m0.bending()
    print(f"  узлов {len(m0.nodes)}, стержней {len(m0.members)}, степеней свободы с узлами {6 * m0.n}")
    print(f"  кручение {k0 / 1000:.1f} кН·м/°, изгиб {kb0 / 1000:.1f} кН/мм, масса каркаса {mass0:.0f} кг")
    en0 = m0.energy(u0)
    print("  где работает жёсткость (доля энергии деформации при кручении / доля массы):")
    msum = sum(by0.values())
    for gr, sh in sorted(en0.items(), key=lambda x: -x[1])[:10]:
        print(f"    {NAMES.get(gr, gr):<36}{sh:>6.0%}{by0.get(gr, 0) / msum:>7.0%}")
    t3 = {g: 3.0 for g in G_}
    m3 = build(t3, [])
    k3 = m3.torsion()[0]
    print(f"  все стенки 3 мм: {k3 / 1000:.1f} кН·м/° при {m3.mass()[0]:.0f} кг — толщиной цель не достать")
    out["bare"] = {"k": k0, "kb": kb0, "mass": mass0, "k3": k3, "mass3": m3.mass()[0], "energy": en0}

    print("\n=== 4. Чувствительность: податливость узлов (голый каркас) ===")
    sweep = []
    for al in P["joint_alpha_sweep"]:
        k = build(t0, [], alpha=al).torsion()[0]
        sweep.append({"alpha": al, "k": k})
        lab = f"узел = {al:g} высоты сечения" if al else "жёсткие узлы"
        print(f"  {lab:<28}{k / 1000:6.1f} кН·м/°")
    out["sweep"] = sweep

    print("\n=== 5. Каждая мера по отдельности (к голому каркасу) ===")
    single = []
    for key, ms in P["measures"].items():
        mm = build(t0, [key])
        k, mass = mm.torsion()[0], mm.mass()[0]
        single.append({"key": key, "name": ms["name"], "dk": k - k0, "dm": mass - mass0})
        print(f"  {ms['name']:<48}{(k - k0) / 1000:+6.1f} кН·м/°  {mass - mass0:+5.1f} кг  → {(k - k0) / max(mass - mass0, 0.05):7.0f} Н·м/° на кг")
    out["single"] = single

    print("\n=== 6. Подбор: толщины и меры под R-STR-01 (наибольший прирост жёсткости на кг) ===")
    t_opt, meas, hist = optimize(tgt)
    for h in hist:
        print(f"  {h['step']:>2}. {h['what']:<58}{h['k'] / 1000:6.1f} кН·м/°  {h['mass']:6.1f} кг")
    md = build(t_opt, meas)
    kd, ud = md.torsion()
    kbd, _ = md.bending()
    massd, byd = md.mass()
    std = md.strength()
    print(f"  ИТОГ: кручение {kd / 1000:.1f} кН·м/° (цель {tgt / 1000:.0f}, порог {thr / 1000:.0f}), изгиб {kbd / 1000:.1f} кН/мм, масса {massd:.0f} кг")
    print(f"  меры: {', '.join(P['measures'][x]['name'] for x in meas)}")
    print(f"  {'группа':<36}{'сечение':>16}{'кг':>7}{'σ 3g':>7}{'запас':>7}")
    rows = []
    for gr, v in G_.items():
        sf = M["yield"] / std[gr] if std.get(gr) else float("inf")
        kg = byd[gr] * (1 + M["joints_extra"])
        b_, h_, t_ = t_opt[gr]
        print(f"    {v['name']:<34}{b_:>4}×{h_:<3}×{t_:<4}{kg:>7.1f}{std.get(gr, 0):>7.0f}{sf:>7.1f}")
        rows.append({"key": gr, "name": v["name"], "b": b_, "h": h_, "t": t_, "t0": v["t"], "t_min": v["t_min"],
                     "kg": kg, "sigma": std.get(gr, 0), "sf": sf})
    print(f"    {'стальные листы':<34}{'0,7 мм':>16}{md.sheet_kg:>7.1f}")
    sf_min = min(r["sf"] for r in rows)
    print(f"  наименьший запас по текучести при 3g: {sf_min:.1f} (нужно {P['loads']['sf_min']})")
    end = md.energy(ud)
    print("  где работает жёсткость решения:")
    msum = sum(byd.values())
    for gr, sh in sorted(end.items(), key=lambda x: -x[1])[:8]:
        print(f"    {NAMES.get(gr, gr):<36}{sh:>6.0%}{byd.get(gr, 0) / msum:>7.0%}")

    print("\n=== 7. Варианты решения ===")
    variants = {}

    def var(key, label, mm=None, **kw):
        m = build(t_opt, meas if mm is None else mm, **kw)
        k, u = m.torsion()
        kbv, _ = m.bending()
        mv = m.mass()[0]
        variants[key] = {"label": label, "k": k, "kb": kbv, "mass": mv, "model": m, "u": u}
        print(f"  {label:<50}{k / 1000:6.1f} кН·м/° ({k / kd - 1:+.0%}), изгиб {kbv / 1000:5.1f} кН/мм, {mv:5.0f} кг")

    var("decision", "решение")
    var("bare", "те же трубы без листов", mm=[])
    var("no_glass", "без вклеенных стёкол (стёкла на резинке)", glass=False)
    var("no_bulk", "без перегородки и полки (как хэтчбек)", mm=[x for x in meas if x != "shelf"], drop=("bulkhead",))
    var("rigid", "жёсткие узлы (ошибка модели)", alpha=0)
    var("soft", "узлы вдвое мягче (alpha = 2)", alpha=2 * P["joint_alpha"])

    print("\n=== 8. Эталон: ВАЗ-2101 той же моделью ===")
    R = P["ref_2101"]
    sec21 = {g: tuple(R["sections"][g]) if g in R["sections"] else (v["b"] * 0.8, v["h"] * 0.8, R["other_t"]) for g, v in G_.items()}
    sh21 = [(q, R["panel_Gt"], False) for q in ("roof_f", "roof_r", "floor_1", "floor_2", "floor_3", "firewall", "shelf",
                                                "apron_L", "apron_R", "quarter_L", "quarter_R")]
    m21 = Model(sec21, R["joint_alpha"], glass=False, sheets=sh21, scale=R["scale"])
    k21, u21 = m21.torsion()
    k21b = Model(sec21, R["joint_alpha"], glass=False, scale=R["scale"]).torsion()[0]
    k21r = Model(sec21, R["joint_alpha"], glass=False, sheets=sh21[:7], scale=R["scale"]).torsion()[0]
    mass21 = m21.mass()[0]
    meas_ = R["measured"]
    print(f"  2101: коробки 0,8–1,2 мм, сварные крыша, пол, щит, полка, брызговики, крылья; стёкла на резинке → {k21 / 1000:.1f} кН·м/°")
    print(f"        без брызговиков и крыльев {k21r / 1000:.1f}; одни коробки без листов {k21b / 1000:.1f} кН·м/°")
    print(f"  замеры «За рулём»: Lada 110 — {meas_['lada110'] / 1000:.1f}, Приора — {meas_['priora'] / 1000:.1f}, средний уровень — {meas_['modern_avg'] / 1000:.0f} кН·м/°")
    out["ref2101"] = {"k": k21, "k_no_side": k21r, "k_no_panels": k21b, "mass": mass21, "measured": meas_}

    print("\n=== 9. Бюджет массы кузова ===")
    budget = SYS["кузов"]["mass"]
    rest = 246
    nf = sum(v["kg"] for v in P["non_frame_kg"].values())
    print(f"  бюджет кузова {budget} кг; стёкла и наружные панели (гл. 3.2) ≈ 99 кг → остаётся {rest} кг")
    for v in P["non_frame_kg"].values():
        print(f"    {v['text']:<44}{v['kg']:>5} кг (оценка)")
    allow = rest - nf
    print(f"  на каркас можно {allow} кг; каркас с листами по расчёту {massd:.0f} кг → запас {allow - massd:+.0f} кг")
    print(f"  удельная жёсткость: {kd / massd:.0f} Н·м/° на кг; Lotus Elise (алюминиевая ванна, открытая) 9800/68 = {9800 / 68:.0f}")
    out["mass"] = {"budget": budget, "rest": rest, "non_frame": nf, "allow": allow, "frame": massd}

    # ---- JSON для виджета ----
    def pack(m, u, scale_u):
        nn = {n: m.idx[n] for n in m.nodes}
        inv = {i: n for n, i in nn.items()}
        en = {}
        for (dofs, kg, *_), (_, _, gr, mi) in zip(m.Ke, m.elems):
            ue = u[dofs]
            en[mi] = 0.5 * ue @ kg @ ue
        mem = []
        for mi, (a, b, gr) in enumerate(m.members):
            L = np.linalg.norm(m.nodes[a] - m.nodes[b])
            mem.append({"a": a, "b": b, "g": gr, "e": en.get(mi, 0) / L})
        disp = {n: [round(float(u[6 * i + d]) * scale_u, 3) for d in range(3)] for n, i in nn.items()}
        return {"nodes": {n: [round(float(c), 1) for c in m.nodes[n]] for n in nn}, "members": mem, "disp": disp,
                "truss": [[inv[i], inv[j], nm] for i, j, _, nm in m.truss]}
    vj = {}
    for key, v in variants.items():
        vj[key] = {"label": v["label"], "k": v["k"], "kb": v["kb"], "mass": v["mass"], **pack(v["model"], v["u"], 1.0)}
    vj["ref2101"] = {"label": "ВАЗ-2101 (эталон)", "k": k21, "kb": m21.bending()[0], "mass": mass21, **pack(m21, u21, 1.0)}
    out.update({
        "target": tgt, "threshold": thr, "alpha": P["joint_alpha"], "measures": meas,
        "decision": {"k": kd, "kb": kbd, "mass": massd, "sf_min": sf_min, "energy": end, "rows": rows},
        "history": hist, "variants": vj, "group_names": {g: v["name"] for g, v in G_.items()},
    })
    dst = ROOT / "docs" / "assets" / "data" / "structure.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, default=float, separators=(",", ":")), encoding="utf-8")
    print(f"\nЗаписано: {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
