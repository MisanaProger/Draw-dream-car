"""Глава 3.3. Аэродинамика: расчётные случаи OpenFOAM (simpleFoam, k-ω SST, половина модели).

Случаи:
  ahmed25 — тело Ахмеда с наклоном кормы 25°: проверка метода на эталонном эксперименте;
  car     — наша машина: лофт кузова гл. 3.2 с колёсными арками и вращающимися колёсами, движущийся пол;
  car_*   — варианты формы (см. VARIANTS).

Запуск:  python models/scripts/aero_cfd.py ahmed25 [--np 4] [--iters 1500]
         python models/scripts/aero_cfd.py car
Случаи пишутся в models/cfd/runs/<имя> (не в git), итоги — в models/cfd/results/<имя>.json.
Нужны OpenFOAM v1912 (пакет openfoam в Ubuntu 24.04), trimesh, manifold3d, networkx.
"""
import argparse
import glob
import importlib.util
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import trimesh
import yaml

ROOT = Path(__file__).resolve().parents[2]
FOAM_RC = "/usr/share/openfoam/etc/bashrc"   # пакет openfoam в Ubuntu
CFD = ROOT / "models" / "cfd"
AE = yaml.safe_load((ROOT / "models" / "project" / "aero.yaml").read_text(encoding="utf-8"))


def load_surfaces():
    spec = importlib.util.spec_from_file_location("sf", ROOT / "models" / "scripts" / "surfaces.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------- Геометрия ----------
def ahmed(slant_deg):
    """Тело Ахмеда: 1044 × 389 × 288 мм, скругление носа R100, скос кормы длиной 222 мм, просвет 50 мм. Метры."""
    A = AE["ahmed"]
    L, W, H, R, s, gap = A["L"], A["W"], A["H"], A["R"], A["slant_len"], A["gap"]
    t = math.radians(slant_deg)
    xs_slant = L - s * math.cos(t)
    xs = np.r_[np.linspace(0, R, 21), np.linspace(R, L, 120)[1:]]
    rings = []
    n = 16                                           # точек на скругление угла сечения
    for x in xs:
        d = R - math.sqrt(max(R ** 2 - (R - x) ** 2, 0.0)) if x < R else 0.0   # отступ носа
        top = H if x <= xs_slant else H - (x - xs_slant) * math.tan(t)
        hw, zb, zt = W / 2 - d, gap + d, gap + top - d
        rc = max(R - d, 1.0) if x < R else R
        rc_top = min(rc, (zt - zb) / 2 - 0.5, hw - 0.5)
        rc_bot = min(rc, (zt - zb) / 2 - 0.5, hw - 0.5)
        if x > xs_slant:                              # у скоса верхние углы острые
            rc_top = 0.5
        pts = []
        for cy, cz, r, a0 in ((hw - rc_bot, zb + rc_bot, rc_bot, -90), (hw - rc_top, zt - rc_top, rc_top, 0),
                              (-hw + rc_top, zt - rc_top, rc_top, 90), (-hw + rc_bot, zb + rc_bot, rc_bot, 180)):
            for i in range(n + 1):
                a = math.radians(a0 + 90 * i / n)
                pts.append((x, cy + r * math.cos(a), cz + r * math.sin(a)))
        rings.append(pts)
    return loft_rings(rings, scale=1e-3)


def loft_rings(rings, scale=1.0):
    m = len(rings[0])
    V = np.array([p for r in rings for p in r], dtype=float)
    F = []
    for i in range(len(rings) - 1):
        for j in range(m):
            a, b = i * m + j, i * m + (j + 1) % m
            F += [(a, b, a + m), (b, b + m, a + m)]
    for i in (0, len(rings) - 1):
        ctr = len(V)
        V = np.vstack([V, V[i * m:(i + 1) * m].mean(axis=0)])
        for j in range(m):
            F.append((ctr, i * m + j, i * m + (j + 1) % m))
    mesh = trimesh.Trimesh(V * scale, np.array(F), process=True)
    return fix(mesh)


def fix(mesh):
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.merge_vertices()
    trimesh.repair.fix_winding(mesh)
    trimesh.repair.fix_normals(mesh)
    return mesh


def car(variant=None):
    """Наша машина: лофт гл. 3.2 (с правками варианта), колёсные арки и колёса. Возвращает {патч: сетка}, метры."""
    SFm = load_surfaces()
    if variant:
        for k, v in variant.get("sketch", {}).items():
            SFm.PF[k] = v
        SFm.S = SFm.SKM.build(SFm.PF)
        SFm.TOP = [SFm.SKM.build(SFm.PF)["pts"][1]] + SFm.S["pts"][2:10]
        for k, v in variant.get("section", {}).items():
            SFm.SEC[k] = v
        for k, v in variant.get("plan", {}).items():
            SFm.PL[k] = v
    V, F = SFm.loft(SFm.SEC["tumblehome_deg"])
    body = fix(trimesh.Trimesh(V, F, process=True))
    C = AE["car"]
    VL = SFm.VL
    RT, TRACK, WB = VL.RT, VL.TRACK, VL.WB
    tyre_w = 185
    cutters = []
    for x in (0.0, WB):
        for sgn in (-1, 1):
            r = RT + C["arch_gap"]
            y_in = TRACK / 2 - tyre_w / 2 - C["arch_side_gap"]
            length = 1200 - y_in
            cyl = trimesh.creation.cylinder(radius=r, height=length, sections=64)
            cyl.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
            cyl.apply_translation([x, sgn * (y_in + length / 2), RT])
            cutters.append(cyl)
    body = body.difference(trimesh.util.concatenate(cutters), engine="manifold")
    wheels = []
    for x in (0.0, WB):
        for sgn in (-1, 1):
            w = trimesh.creation.cylinder(radius=RT, height=tyre_w, sections=64)
            w.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
            w.apply_translation([x, sgn * TRACK / 2, RT - C["tyre_sink"]])
            wheels.append(w)
    # деление кузова на зоны для сил по частям
    S = SFm.S
    tri = body.triangles
    cen = tri.mean(axis=1)
    nrm = body.face_normals
    belt = SFm.BELT
    zone = np.full(len(cen), "sides", dtype=object)
    zone[cen[:, 0] < S["x_cowl"]] = "front"
    zone[(cen[:, 0] >= S["x_cowl"]) & (cen[:, 0] <= S["x_roof_end"]) & (cen[:, 2] > belt)] = "cabin"
    zone[cen[:, 0] > S["x_roof_end"]] = "rear"
    zone[nrm[:, 2] < -0.5] = "under"
    parts = {}
    for zname in ("front", "cabin", "sides", "rear", "under"):
        mask = zone == zname
        parts[zname] = trimesh.Trimesh(body.vertices, body.faces[mask], process=False)
    fw = [w for w in wheels if w.bounds[0][0] < WB / 2]
    rw = [w for w in wheels if w.bounds[0][0] >= WB / 2]
    parts["wheelF"] = trimesh.util.concatenate(fw)
    parts["wheelR"] = trimesh.util.concatenate(rw)
    for k in parts:
        parts[k].apply_scale(1e-3)
    info = {"A_full": None, "wheel_r": RT / 1000, "wheelF_x": 0.0, "wheelR_x": WB / 1000, "track": TRACK / 1000,
            "z_wheel": (RT - C["tyre_sink"]) / 1000, "body_volume_m3": body.volume / 1e9,
            "watertight": bool(body.is_watertight)}
    return parts, info


def frontal_area(meshes, res=0.005):
    """Площадь тени на плоскость yz (растром), м²."""
    pts = []
    for m in meshes:
        pts.append(m)
    allm = trimesh.util.concatenate(pts)
    (x0, y0, z0), (x1, y1, z1) = allm.bounds
    ys = np.arange(y0, y1, res) + res / 2
    zs = np.arange(max(z0, 0.0), z1, res) + res / 2
    Y, Z = np.meshgrid(ys, zs)
    origins = np.c_[np.full(Y.size, x0 - 1.0), Y.ravel(), Z.ravel()]
    dirs = np.tile([1.0, 0, 0], (Y.size, 1))
    hit = allm.ray.intersects_any(origins, dirs)
    return hit.sum() * res * res


# ---------- Случай OpenFOAM ----------
HEADER = """FoamFile
{{
    version     2.0;
    format      ascii;
    class       {cls};
    object      {obj};
}}
"""


def w(path, cls, obj, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER.format(cls=cls, obj=obj) + body)


def write_case(case, parts, cfg):
    """parts: {патч: trimesh}, cfg: домен, уровни, скорость, ссылки для коэффициентов, граничные условия колёс."""
    if case.exists():
        shutil.rmtree(case)
    (case / "constant" / "triSurface").mkdir(parents=True)
    for name, m in parts.items():
        m.export(case / "constant" / "triSurface" / f"{name}.stl")
    d = cfg["domain"]
    (x0, x1), (y0, y1), (z0, z1) = d["x"], d["y"], d["z"]
    h = cfg["base"]
    nx, ny, nz = (round((x1 - x0) / h), round((y1 - y0) / h), round((z1 - z0) / h))
    w(case / "system" / "blockMeshDict", "dictionary", "blockMeshDict", f"""
convertToMeters 1;
vertices
(
    ({x0} {y0} {z0}) ({x1} {y0} {z0}) ({x1} {y1} {z0}) ({x0} {y1} {z0})
    ({x0} {y0} {z1}) ({x1} {y0} {z1}) ({x1} {y1} {z1}) ({x0} {y1} {z1})
);
blocks ( hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1) );
boundary
(
    inlet  {{ type patch; faces ((0 4 7 3)); }}
    outlet {{ type patch; faces ((1 2 6 5)); }}
    ground {{ type wall;  faces ((0 3 2 1)); }}
    top    {{ type patch; faces ((4 5 6 7)); }}
    side   {{ type patch; faces ((3 7 6 2)); }}
    sym    {{ type symmetryPlane; faces ((0 1 5 4)); }}
);
""")
    geo = "\n".join(f"    {n}.stl {{ type triSurfaceMesh; name {n}; }}" for n in parts)
    boxes = "\n".join(f"    box{i} {{ type searchableBox; min ({b[0][0]} {b[0][1]} {b[0][2]}); max ({b[1][0]} {b[1][1]} {b[1][2]}); }}"
                      for i, (b, _) in enumerate(cfg["boxes"]))
    ref_s = "\n".join(f"        {n} {{ level ({lv} {lv}); patchInfo {{ type wall; }} }}"
                      for n, lv in ((n, cfg["levels"].get(n, cfg["levels"]["default"])) for n in parts))
    ref_r = "\n".join(f"        box{i} {{ mode inside; levels ((1e15 {lv})); }}" for i, (_, lv) in enumerate(cfg["boxes"]))
    loc = cfg["inside"]
    w(case / "system" / "snappyHexMeshDict", "dictionary", "snappyHexMeshDict", f"""
castellatedMesh true;
snap            true;
addLayers       false;
geometry
{{
{geo}
{boxes}
}}
castellatedMeshControls
{{
    maxLocalCells 4000000;
    maxGlobalCells 8000000;
    minRefinementCells 10;
    maxLoadUnbalance 0.10;
    nCellsBetweenLevels 3;
    features ();
    refinementSurfaces
    {{
{ref_s}
    }}
    resolveFeatureAngle 30;
    refinementRegions
    {{
{ref_r}
    }}
    locationInMesh ({loc[0]} {loc[1]} {loc[2]});
    allowFreeStandingZoneFaces true;
}}
snapControls
{{
    nSmoothPatch 3;
    tolerance 2.0;
    nSolveIter 50;
    nRelaxIter 5;
    nFeatureSnapIter 10;
    implicitFeatureSnap true;
    explicitFeatureSnap false;
    multiRegionFeatureSnap false;
}}
addLayersControls {{ relativeSizes true; layers {{ }} expansionRatio 1.2; finalLayerThickness 0.5; minThickness 0.1;
    nGrow 0; featureAngle 60; nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3; nSmoothThickness 10;
    maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3; minMedialAxisAngle 90; nBufferCellsNoExtrude 0; nLayerIter 50; }}
meshQualityControls
{{
    maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80; minVol 1e-13; minTetQuality -1e30;
    minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05; minVolRatio 0.01; minTriangleTwist -1;
    nSmoothScale 4; errorReduction 0.75;
}}
mergeTolerance 1e-6;
""")
    U = cfg["U"]
    I, lt = 0.005, cfg["lt"]
    k = 1.5 * (U * I) ** 2
    om = math.sqrt(k) / (0.09 ** 0.25 * lt)
    ground_U = f"type fixedValue; value uniform ({U} 0 0);" if cfg["moving_ground"] else "type noSlip;"
    body_names = [n for n in parts if not n.startswith("wheel")]
    wheel_bc = ""
    for n in parts:
        if n.startswith("wheel"):
            wx = cfg["wheels"][n]
            wheel_bc += f"    {n} {{ type rotatingWallVelocity; origin ({wx} 0 {cfg['z_wheel']}); axis (0 1 0); omega {U / cfg['wheel_r']:.4f}; }}\n"
    walls = "|".join(parts)
    w(case / "0.orig" / "U", "volVectorField", "U", f"""
dimensions [0 1 -1 0 0 0 0];
internalField uniform ({U} 0 0);
boundaryField
{{
    #includeEtc "caseDicts/setConstraintTypes"
    inlet {{ type fixedValue; value uniform ({U} 0 0); }}
    outlet {{ type inletOutlet; inletValue uniform (0 0 0); value uniform ({U} 0 0); }}
    ground {{ {ground_U} }}
    "(top|side)" {{ type slip; }}
    sym {{ type symmetryPlane; }}
    "({'|'.join(body_names)})" {{ type noSlip; }}
{wheel_bc}}}
""")
    w(case / "0.orig" / "p", "volScalarField", "p", f"""
dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField
{{
    #includeEtc "caseDicts/setConstraintTypes"
    inlet {{ type zeroGradient; }}
    outlet {{ type fixedValue; value uniform 0; }}
    "(ground|top|side|{walls})" {{ type zeroGradient; }}
    sym {{ type symmetryPlane; }}
}}
""")
    for fld, val, wf in (("k", k, "kqRWallFunction"), ("omega", om, "omegaWallFunction")):
        dim = "[0 2 -2 0 0 0 0]" if fld == "k" else "[0 0 -1 0 0 0 0]"
        w(case / "0.orig" / fld, "volScalarField", fld, f"""
dimensions {dim};
internalField uniform {val:.6g};
boundaryField
{{
    #includeEtc "caseDicts/setConstraintTypes"
    inlet {{ type fixedValue; value uniform {val:.6g}; }}
    outlet {{ type inletOutlet; inletValue uniform {val:.6g}; value uniform {val:.6g}; }}
    "(top|side)" {{ type slip; }}
    sym {{ type symmetryPlane; }}
    "(ground|{walls})" {{ type {wf}; value uniform {val:.6g}; }}
}}
""")
    w(case / "0.orig" / "nut", "volScalarField", "nut", f"""
dimensions [0 2 -1 0 0 0 0];
internalField uniform 0;
boundaryField
{{
    #includeEtc "caseDicts/setConstraintTypes"
    inlet {{ type calculated; value uniform 0; }}
    outlet {{ type calculated; value uniform 0; }}
    "(top|side)" {{ type calculated; value uniform 0; }}
    sym {{ type symmetryPlane; }}
    "(ground|{walls})" {{ type nutkWallFunction; value uniform 0; }}
}}
""")
    w(case / "constant" / "transportProperties", "dictionary", "transportProperties",
      "transportModel Newtonian;\nnu 1.5e-05;\n")
    w(case / "constant" / "turbulenceProperties", "dictionary", "turbulenceProperties",
      "simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs off; }\n")
    w(case / "system" / "controlDict", "dictionary", "controlDict", f"""
application simpleFoam;
startFrom latestTime; startTime 0; stopAt endTime; endTime {cfg['iters']}; deltaT 1;
writeControl timeStep; writeInterval {cfg['write']}; purgeWrite 0; writeFormat ascii; writePrecision 8;
writeCompression off; timeFormat general; timePrecision 6; runTimeModifiable true;
// силы считает foam_forces.py по сохранённым полям: function objects в пакетной сборке v1912 не работают
""")
    w(case / "system" / "fvSchemes", "dictionary", "fvSchemes", """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; grad(k) cellLimited Gauss linear 1; grad(omega) cellLimited Gauss linear 1; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwindV grad(U);
    div(phi,k) bounded Gauss upwind;
    div(phi,omega) bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
    div(div(phi,U)) Gauss linear;
}
laplacianSchemes { default Gauss linear limited 0.333; }
interpolationSchemes { default linear; }
snGradSchemes { default limited 0.333; }
wallDist { method meshWave; }
""")
    w(case / "system" / "fvSolution", "dictionary", "fvSolution", """
solvers
{
    p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.1; }
    Phi { solver GAMG; smoother GaussSeidel; tolerance 1e-6; relTol 0.01; }
    "(U|k|omega)" { solver smoothSolver; smoother GaussSeidel; nSweeps 2; tolerance 1e-8; relTol 0.1; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent false; }
potentialFlow { nNonOrthogonalCorrectors 5; }
relaxationFactors { fields { p 0.3; } equations { U 0.7; k 0.5; omega 0.5; } }
cache { grad(U); }
""")
    w(case / "system" / "decomposeParDict", "dictionary", "decomposeParDict",
      f"numberOfSubdomains {cfg['np']};\nmethod hierarchical;\n"
      f"coeffs {{ n ({cfg['np']} 1 1); order xyz; }}\nhierarchicalCoeffs {{ n ({cfg['np']} 1 1); delta 0.001; order xyz; }}\n")
    w(case / "system" / "meshQualityDict", "dictionary", "meshQualityDict", "")


def run(case, np_, log):
    def sh(cmd):
        with open(log, "a") as f:
            f.write(f"\n### {cmd}\n")
            f.flush()
            r = subprocess.run(f"source {FOAM_RC} >/dev/null 2>&1; {cmd}", shell=True, cwd=case, stdout=f,
                               stderr=subprocess.STDOUT, executable="/bin/bash")
        if r.returncode:
            raise SystemExit(f"ошибка: {cmd} (см. {log})")
    par = f"mpirun --allow-run-as-root --oversubscribe -np {np_}"
    sh("rm -rf 0 && cp -r 0.orig 0 && blockMesh")
    sh("decomposePar -force")
    sh(f"{par} snappyHexMesh -overwrite -parallel")
    sh("for d in processor*; do rm -rf $d/0; cp -r 0.orig $d/0; done")
    sh(f"{par} checkMesh -parallel -constant")
    sh(f"{par} simpleFoam -parallel")


def coeffs(case, parts, cfg, avg_n):
    """Коэффициенты по сохранённым шагам; среднее по последним avg_n записям."""
    spec = importlib.util.spec_from_file_location("ff", ROOT / "models" / "scripts" / "foam_forces.py")
    FF = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(FF)
    q = 0.5 * FF.RHO * cfg["U"] ** 2 * cfg["aref_half"]
    names = list(parts)
    hist = []
    for t in FF.write_times(case):
        f = FF.case_forces(case, t, names)
        row = {"t": t}
        for n in names:
            Fp, Fv = f[n]
            row[n] = {"Cd_p": Fp[0] / q, "Cd_v": Fv[0] / q, "Cl": (Fp[2] + Fv[2]) / q}
        row["total"] = {k: sum(row[n][k] for n in names) for k in ("Cd_p", "Cd_v", "Cl")}
        hist.append(row)
    last = hist[-avg_n:]
    out = {}
    for n in ["total"] + names:
        cdp = np.mean([r[n]["Cd_p"] for r in last])
        cdv = np.mean([r[n]["Cd_v"] for r in last])
        out[n] = {"Cd": float(cdp + cdv), "Cd_p": float(cdp), "Cd_v": float(cdv),
                  "Cl": float(np.mean([r[n]["Cl"] for r in last])),
                  "Cd_spread": float(np.ptp([r[n]["Cd_p"] + r[n]["Cd_v"] for r in last]))}
    out["history"] = [[r["t"], round(r["total"]["Cd_p"] + r["total"]["Cd_v"], 5)] for r in hist]
    return out


def cells(case, log):
    txt = Path(log).read_text()
    i = txt.rfind("cells:")
    return int(txt[i:].split()[1]) if i >= 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--np", type=int, default=4)
    ap.add_argument("--iters", type=int, default=None)
    ap.add_argument("--only-write", action="store_true")
    ap.add_argument("--post", action="store_true", help="только посчитать силы по готовому случаю")
    args = ap.parse_args()
    name = args.case
    runs, res = CFD / "runs", CFD / "results"
    runs.mkdir(parents=True, exist_ok=True)
    res.mkdir(parents=True, exist_ok=True)
    case = runs / name
    if name.startswith("ahmed"):
        slant = float(name[5:])
        A = AE["ahmed"]
        body = ahmed(slant)
        parts = {"body": body}
        L = A["L"] / 1000
        cfg = dict(AE["mesh_ahmed"])
        cfg.update(U=A["U"], lt=0.01, moving_ground=False, wheels={}, cofr=L / 2, lref=L,
                   aref_half=A["W"] * A["H"] / 2e6, np=args.np, iters=args.iters or AE["iters"], write=AE["write"])
        meta = {"slant": slant, "Aref_full": A["W"] * A["H"] / 1e6, "U": A["U"]}
    else:
        variant = AE["variants"].get(name) if name != "car" else None
        parts, info = car(variant)
        A_full = frontal_area(list(parts.values()))
        cfg = dict(AE["mesh_car"])
        cfg.update(U=AE["car"]["U"], lt=0.05, moving_ground=True,
                   wheels={"wheelF": info["wheelF_x"], "wheelR": info["wheelR_x"]},
                   z_wheel=info["z_wheel"], wheel_r=info["wheel_r"], cofr=info["wheelR_x"] / 2,
                   lref=info["wheelR_x"], aref_half=A_full / 2, np=args.np, iters=args.iters or AE["iters"], write=AE["write"])
        meta = {"Aref_full": A_full, "U": AE["car"]["U"], "info": info, "variant": variant}
    if not args.post:
        write_case(case, parts, cfg)
    print(f"{name}: случай записан в {case.relative_to(ROOT)}; A = {meta['Aref_full']:.3f} м²")
    if args.only_write:
        return
    log = case / "log.run"
    if not args.post:
        run(case, args.np, log)
    out = {"case": name, "cells": cells(case, log), **meta}
    out.update(coeffs(case, parts, cfg, AE["avg_writes"]))
    out["CdA_full"] = out["total"]["Cd"] * meta["Aref_full"]
    (res / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: Cd = {out['total']['Cd']:.3f} (разброс {out['total']['Cd_spread']:.3f}), CdA = {out['CdA_full']:.3f} м², ячеек {out['cells']}")


if __name__ == "__main__":
    main()
