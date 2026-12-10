"""Учебные компоновочные модели в формате glTF (.glb): эталон ВАЗ-2101 и наша машина (гл. 2.2).

Модели намеренно схематичные: габаритный объём, колёса, оси и H-точки
пассажиров, у нашей машины — ещё зоны под полом и баллоны метана. Это не кузов, а «скелет» компоновки.

Запуск:  python models/scripts/build_package.py
         (для нашей машины сначала python models/scripts/vehicle_layout.py — он пишет layout.json)
Результат: docs/assets/models/vaz2101_package.glb, docs/assets/models/our_package.glb
"""
import json
from pathlib import Path

import trimesh
import yaml

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "models" / "reference" / "vaz2101.yaml"
OUT = ROOT / "docs" / "assets" / "models" / "vaz2101_package.glb"
LAYOUT = ROOT / "docs" / "assets" / "data" / "layout.json"
OUT_OURS = ROOT / "docs" / "assets" / "models" / "our_package.glb"


def v(d, key):
    return d[key]["value"] / 1000.0  # мм -> м


def material(rgba):
    return trimesh.visual.material.PBRMaterial(
        baseColorFactor=rgba, metallicFactor=0.0, roughnessFactor=0.8,
        alphaMode="BLEND" if rgba[3] < 255 else "OPAQUE")


def colored(mesh, rgba):
    mesh.visual = trimesh.visual.TextureVisuals(material=material(rgba))
    return mesh


def main():
    ref = yaml.safe_load(REF.read_text(encoding="utf-8"))
    dim, wh, occ = ref["dimensions"], ref["wheels"], ref["occupants"]

    L, W, H = v(dim, "length"), v(dim, "width"), v(dim, "height")
    wb, tf, tr = v(dim, "wheelbase"), v(dim, "track_front"), v(dim, "track_rear")
    clr, ohf = v(dim, "ground_clearance"), v(dim, "overhang_front")
    D, bw = v(wh, "diameter"), wh["width"]["value"] / 1000.0

    # Система координат glTF: Y вверх. X — вперёд, Z — вбок.
    scene = trimesh.Scene()

    # Габаритный объём (полупрозрачный) от дорожного просвета до полной высоты.
    env = trimesh.creation.box(extents=[L, H - clr, W])
    env.apply_translation([ohf - L / 2, clr + (H - clr) / 2, 0])
    scene.add_geometry(colored(env, [70, 110, 170, 60]), node_name="envelope")

    # Колёса: передняя ось в x=0, задняя в x=-wb. Ось цилиндра trimesh — Z, то есть поперёк машины.
    for x, track, axle in [(0.0, tf, "front"), (-wb, tr, "rear")]:
        for side in (-1, 1):
            wheel = trimesh.creation.cylinder(radius=D / 2, height=bw, sections=48)
            wheel.apply_translation([x, D / 2, side * track / 2])
            scene.add_geometry(colored(wheel, [30, 30, 30, 255]), node_name=f"wheel_{axle}_{side}")
        axle_bar = trimesh.creation.cylinder(radius=0.02, height=track)
        axle_bar.apply_translation([x, D / 2, 0])
        scene.add_geometry(colored(axle_bar, [200, 120, 40, 255]), node_name=f"axle_{axle}")

    # H-точки пассажиров (оценки) — сферы.
    for row in ("front", "rear"):
        hx = -occ[f"{row}_h_point_x_from_front_axle"]["value"] / 1000.0
        hz = occ[f"{row}_h_point_z_from_ground"]["value"] / 1000.0
        dy = occ["seat_y_offset"]["value"] / 1000.0
        for side in (-1, 1):
            s = trimesh.creation.icosphere(subdivisions=2, radius=0.06)
            s.apply_translation([hx, hz, side * dy])
            scene.add_geometry(colored(s, [220, 60, 60, 255]), node_name=f"h_point_{row}_{side}")

    # Земля под машиной — плоскость для ориентира.
    ground = trimesh.creation.box(extents=[L + 1.0, 0.005, W + 1.0])
    ground.apply_translation([ohf - L / 2, -0.003, 0])
    scene.add_geometry(colored(ground, [200, 200, 200, 255]), node_name="ground")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    scene.export(OUT)
    print(f"saved {OUT.relative_to(ROOT)}  ({OUT.stat().st_size/1024:.0f} KB)")


def box(scene, x0, x1, z0, z1, w, rgba, name):
    """Брусок в координатах книги: x — назад от передней оси, z — вверх, мм."""
    b = trimesh.creation.box(extents=[(x1 - x0) / 1000, (z1 - z0) / 1000, w / 1000])
    b.apply_translation([-(x0 + x1) / 2000, (z0 + z1) / 2000, 0])
    scene.add_geometry(colored(b, rgba), node_name=name)


def cylinder_y(scene, x, z, od, length, rgba, name):
    """Поперечный баллон: ось вдоль ширины машины."""
    c = trimesh.creation.capsule(height=max(length - od, 1) / 1000, radius=od / 2000, count=[24, 12])
    c.apply_translation([-x / 1000, z / 1000, 0])
    scene.add_geometry(colored(c, rgba), node_name=name)


def build_ours():
    L = json.loads(LAYOUT.read_text(encoding="utf-8"))
    scene = trimesh.Scene()
    wb, lf, length, height, clr = L["wb"], L["lf"], L["L"], L["H"], L["clearance"]
    width, track, D = 1750, L["track"], L["D"]
    box(scene, -lf, length - lf, clr, height, width, [70, 110, 170, 50], "envelope")
    for x, axle in [(0, "front"), (wb, "rear")]:
        for side in (-1, 1):
            w = trimesh.creation.cylinder(radius=D / 2000, height=0.185, sections=48)
            w.apply_translation([-x / 1000, D / 2000, side * track / 2000])
            scene.add_geometry(colored(w, [30, 30, 30, 255]), node_name=f"wheel_{axle}_{side}")
    z1, z2, z3 = L["z1"], L["z2"], L["z3"]
    box(scene, z1["x0"], z1["x1"], clr, clr + z1["h"], z1["w"], [230, 160, 40, 170], "zone_Z1")
    box(scene, z2["x0"], z2["x1"], clr, clr + z2["h"], z2["w"], [220, 90, 40, 170], "zone_Z2")
    c = L["cng_best"]
    gap = 20
    for i in range(c["n2"]):
        x = z2["x0"] + gap + c["od2"] / 2 + i * (c["od2"] + gap)
        cylinder_y(scene, x, clr + 25 + c["od2"] / 2, c["od2"], c["l2"], [90, 200, 120, 255], f"cng_z2_{i}")
    zb = z3["z_floor"] - z3["depth"]
    for i in range(c["n3"]):
        x = z3["x0"] + gap + c["od3"] / 2 + i * (c["od3"] + gap)
        cylinder_y(scene, x, zb + gap + c["od3"] / 2, c["od3"], c["l3"], [90, 200, 120, 255], f"cng_z3_{i}")
    for row, x, z in (("front", L["x_front_h"], L["zf"]), ("rear", L["x_rear_h"], L["zr"])):
        for side in (-1, 1):
            sp = trimesh.creation.icosphere(subdivisions=2, radius=0.06)
            sp.apply_translation([-x / 1000, z / 1000, side * 0.37])
            scene.add_geometry(colored(sp, [220, 60, 60, 255]), node_name=f"h_point_{row}_{side}")
    ground = trimesh.creation.box(extents=[(length + 1000) / 1000, 0.005, (width + 1000) / 1000])
    ground.apply_translation([-(length / 2 - lf) / 1000, -0.003, 0])
    scene.add_geometry(colored(ground, [200, 200, 200, 255]), node_name="ground")
    scene.export(OUT_OURS)
    print(f"saved {OUT_OURS.relative_to(ROOT)}  ({OUT_OURS.stat().st_size/1024:.0f} KB)")


if __name__ == "__main__":
    main()
    if LAYOUT.exists():
        build_ours()
