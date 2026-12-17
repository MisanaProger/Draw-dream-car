"""Силы на стенках из полей OpenFOAM (ASCII, разбиение по процессорам) — без function objects.

Сила давления:  F_p = ρ Σ p_f S_f           (p — кинематическое давление, S_f — вектор площади грани, смотрит в тело)
Сила трения:    F_v = ρ Σ ν_эфф (U_c − U_w)_t / Δ |S_f|,  Δ — расстояние от центра ячейки до грани по нормали
Пристеночная функция nutkWallFunction хранит ν_t на грани, поэтому ν_эфф = ν + ν_t даёт то же касательное
напряжение, что и сам решатель.
"""
import re
from pathlib import Path

import numpy as np

NU = 1.5e-5
RHO = 1.225


def _list_block(txt, start=0):
    """Найти «N\\n(\\n ... \\n)» после позиции start; вернуть (n, тело, конец)."""
    m = re.compile(r"\n(\d+)\s*\n\(").search(txt, start)
    n = int(m.group(1))
    a = m.end()
    depth, i = 1, a
    while depth:
        c = txt[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        i += 1
    return n, txt[a:i - 1], i


def read_points(f):
    n, body, _ = _list_block(Path(f).read_text())
    return np.array(body.replace("(", " ").replace(")", " ").split(), dtype=float).reshape(n, 3)


def read_labels(f):
    txt = Path(f).read_text()
    n, body, _ = _list_block(txt)
    return np.array(body.split(), dtype=np.int64)


def read_faces(f, idx=None):
    txt = Path(f).read_text()
    n, body, _ = _list_block(txt)
    lines = body.strip().split("\n")
    if idx is not None:
        lines = [lines[i] for i in idx]
    return [np.array(l[l.index("(") + 1:l.rindex(")")].split(), dtype=np.int64) for l in lines]


def read_boundary(f):
    txt = Path(f).read_text()
    out = {}
    for m in re.finditer(r"(\w+)\s*\{([^}]*)\}", txt[txt.index("(", txt.index("FoamFile") + 50):]):
        d = m.group(2)
        nf = re.search(r"nFaces\s+(\d+)", d)
        sf = re.search(r"startFace\s+(\d+)", d)
        if nf and sf:
            out[m.group(1)] = (int(sf.group(1)), int(nf.group(1)))
    return out


def read_internal(f, ncomp):
    txt = Path(f).read_text()
    i = txt.index("internalField")
    head = txt[i:i + 200]
    if "uniform" in head.split("\n")[0] and "nonuniform" not in head.split("\n")[0]:
        val = head.split("uniform", 1)[1].split(";")[0]
        return np.array(val.replace("(", " ").replace(")", " ").split(), dtype=float), True
    n, body, _ = _list_block(txt, i)
    arr = np.array(body.replace("(", " ").replace(")", " ").split(), dtype=float)
    return arr.reshape(n, ncomp) if ncomp > 1 else arr, False


def read_patch_value(f, patch, ncomp, nfaces):
    txt = Path(f).read_text()
    bf = txt.index("boundaryField")
    m = re.search(r"\n\s*" + re.escape(patch) + r"\s*\n\s*\{", txt[bf:])
    if m is None:
        return None
    s = bf + m.end()
    e = txt.index("}", s)
    blk = txt[s:e]
    vm = re.search(r"value\s+(nonuniform|uniform)", blk)
    if vm is None:
        return None
    if vm.group(1) == "uniform":
        val = blk[vm.end():].split(";")[0]
        v = np.array(val.replace("(", " ").replace(")", " ").split(), dtype=float)
        return np.tile(v, (nfaces, 1)) if ncomp > 1 else np.full(nfaces, v[0])
    n, body, _ = _list_block(txt, s + vm.end() - 1)
    arr = np.array(body.replace("(", " ").replace(")", " ").split(), dtype=float)
    return arr.reshape(n, ncomp) if ncomp > 1 else arr


def face_geom(pts, faces):
    cf, sf = np.zeros((len(faces), 3)), np.zeros((len(faces), 3))
    for k, fc in enumerate(faces):
        p = pts[fc]
        c0 = p.mean(axis=0)
        a = np.zeros(3)
        cw = np.zeros(3)
        aw = 0.0
        for i in range(len(fc)):
            t = np.cross(p[i] - c0, p[(i + 1) % len(fc)] - c0) / 2
            a += t
            ta = np.linalg.norm(t)
            cw += ta * (c0 + p[i] + p[(i + 1) % len(fc)]) / 3
            aw += ta
        sf[k] = a
        cf[k] = cw / aw if aw > 0 else c0
    return cf, sf


def processor_geom(pdir, patches):
    """Геометрия граней нужных патчей и центры их ячеек — один раз на процессор."""
    pm = pdir / "constant" / "polyMesh"
    bnd = read_boundary(pm / "boundary")
    wanted = {pt: bnd[pt] for pt in patches if pt in bnd and bnd[pt][1] > 0}
    if not wanted:
        return {}
    pts = read_points(pm / "points")
    owner = read_labels(pm / "owner")
    neigh = read_labels(pm / "neighbour")
    nint = len(neigh)
    all_idx = np.concatenate([np.arange(s, s + n) for s, n in wanted.values()])
    cells = np.unique(owner[all_idx])
    sel = np.isin(owner, cells)
    sel[:nint] |= np.isin(neigh, cells)
    fidx = np.nonzero(sel)[0]
    n, body, _ = _list_block((pm / "faces").read_text())
    lines = body.strip().split("\n")
    fl = [np.array(lines[i][lines[i].index("(") + 1:lines[i].rindex(")")].split(), dtype=np.int64) for i in fidx]
    cfa, sfa = face_geom(pts, fl)
    area = np.linalg.norm(sfa, axis=1)
    pos = {c: i for i, c in enumerate(cells)}
    cc_sum = np.zeros((len(cells), 3))
    w_sum = np.zeros(len(cells))
    for j, fi in enumerate(fidx):
        for c in ((owner[fi],) if fi >= nint else (owner[fi], neigh[fi])):
            k = pos.get(c)
            if k is not None:
                cc_sum[k] += cfa[j] * area[j]
                w_sum[k] += area[j]
    ccent = cc_sum / w_sum[:, None]
    row = {fi: j for j, fi in enumerate(fidx)}
    out = {}
    for name, (s0, nf) in wanted.items():
        idx = np.arange(s0, s0 + nf)
        js = np.array([row[i] for i in idx])
        own = owner[idx]
        out[name] = {"nf": nf, "own": own, "cf": cfa[js], "sf": sfa[js], "C": ccent[[pos[o] for o in own]]}
    return out


def processor_forces(pdir, time, geo):
    tdir = pdir / str(time)
    p, p_uni = read_internal(tdir / "p", 1)
    U, U_uni = read_internal(tdir / "U", 3)
    out = {}
    for name, g in geo.items():
        nf, own, cf, sf, C = g["nf"], g["own"], g["cf"], g["sf"], g["C"]
        pc = np.full(nf, p[0]) if p_uni else p[own]
        Uc = np.tile(U, (nf, 1)) if U_uni else U[own]
        Uw = read_patch_value(tdir / "U", name, 3, nf)
        Uw = np.zeros((nf, 3)) if Uw is None else Uw
        nut = read_patch_value(tdir / "nut", name, 1, nf)
        nut = np.zeros(nf) if nut is None else nut
        a = np.linalg.norm(sf, axis=1)
        nrm = sf / a[:, None]
        delta = np.abs(np.einsum("ij,ij->i", cf - C, nrm))
        du = Uc - Uw
        du_t = du - np.einsum("ij,ij->i", du, nrm)[:, None] * nrm
        tau = (NU + nut)[:, None] * du_t / delta[:, None]
        out[name] = (RHO * (pc[:, None] * sf).sum(axis=0), RHO * (tau * a[:, None]).sum(axis=0))
    return out


_GEO = {}


def case_forces(case, time, patches):
    tot = {p: [np.zeros(3), np.zeros(3)] for p in patches}
    for pdir in sorted(Path(case).glob("processor*")):
        key = (str(pdir), tuple(patches))
        if key not in _GEO:
            _GEO[key] = processor_geom(pdir, patches)
        for name, (Fp, Fv) in processor_forces(pdir, time, _GEO[key]).items():
            tot[name][0] += Fp
            tot[name][1] += Fv
    return tot


def write_times(case):
    ts = []
    for d in Path(case, "processor0").iterdir():
        try:
            ts.append(int(d.name))
        except ValueError:
            pass
    return sorted(t for t in ts if t > 0)
