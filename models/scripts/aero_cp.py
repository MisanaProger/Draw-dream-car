"""Глава 3.3. Давление на кузове: Cp по расчёту OpenFOAM, раскраска 3D-модели.

Запуск:  python models/scripts/aero_cp.py [car]   (после aero_cfd.py car)
Пишет docs/assets/models/<случай>_cp.glb и docs/assets/data/<случай>_cp.json (сводка).
Cp = p / (U²/2): p — кинематическое давление OpenFOAM, на выходе p = 0 (давление набегающего потока).
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ff", ROOT / "models" / "scripts" / "foam_forces.py")
FF = importlib.util.module_from_spec(spec)
spec.loader.exec_module(FF)


def colormap(cp):
    """Синий — разрежение (Cp −1 и ниже), белый — 0, красный — торможение (Cp +1)."""
    t = np.clip(cp, -1, 1)
    r = np.where(t > 0, 1.0, 1 + t)
    b = np.where(t < 0, 1.0, 1 - t)
    g = 1 - np.abs(t)
    c = np.c_[0.15 + 0.85 * r, 0.15 + 0.85 * g, 0.15 + 0.85 * b]
    return (np.c_[c, np.ones(len(t))] * 255).astype(np.uint8)


def main(name="car"):
    case = ROOT / "models" / "cfd" / "runs" / name
    stls = sorted((case / "constant" / "triSurface").glob("*.stl"))
    patches = [f.stem for f in stls]
    times = FF.write_times(case)[-8:]
    U = 30.0
    cf_all, cp_all = [], []
    for pdir in sorted(case.glob("processor*")):
        geo = FF.processor_geom(pdir, patches)
        if not geo:
            continue
        acc = {n: 0.0 for n in geo}
        for t in times:
            p, uni = FF.read_internal(pdir / str(t) / "p", 1)
            for n, g in geo.items():
                acc[n] = acc[n] + (np.full(g["nf"], p[0]) if uni else p[g["own"]])
        for n, g in geo.items():
            cf_all.append(g["cf"])
            cp_all.append(acc[n] / len(times) / (0.5 * U ** 2))
    cf = np.vstack(cf_all)
    cp = np.concatenate(cp_all)
    tree = cKDTree(cf)
    scene = trimesh.Scene()
    summary = {}
    for f in stls:
        m = trimesh.load(f)
        c = m.triangles_center.copy()
        c[:, 1] = np.abs(c[:, 1])
        _, idx = tree.query(c)
        fcp = cp[idx]
        summary[f.stem] = {"cp_min": float(fcp.min()), "cp_max": float(fcp.max())}
        m.unmerge_vertices()
        m.visual = trimesh.visual.ColorVisuals(m, face_colors=colormap(fcp))
        # glTF: y вверх, x назад → поворот осей как в build_package.py
        m.vertices = np.c_[-m.vertices[:, 0], m.vertices[:, 2], m.vertices[:, 1]]
        scene.add_geometry(m, node_name=f.stem)
    out = ROOT / "docs" / "assets" / "models" / f"{name}_cp.glb"
    scene.export(out)
    (ROOT / "docs" / "assets" / "data" / f"{name}_cp.json").write_text(
        json.dumps({"cp_min": float(cp.min()), "cp_max": float(cp.max()), "parts": summary}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"{name}: Cp от {cp.min():.2f} до {cp.max():.2f}; записано {out.relative_to(ROOT)} ({out.stat().st_size / 1024:.0f} КБ)")
    for k, v in summary.items():
        print(f"  {k:<8} Cp {v['cp_min']:+.2f} … {v['cp_max']:+.2f}")


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["car"]))
