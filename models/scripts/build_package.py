"""Учебная компоновочная модель эталона (ВАЗ-2101) в формате glTF (.glb).

Модель намеренно схематичная: габаритный объём, колёса, оси и H-точки
пассажиров. Это не кузов, а «скелет» компоновки — с него начинается часть II книги.

Запуск:  python models/scripts/build_package.py
Результат: docs/assets/models/vaz2101_package.glb
"""
from pathlib import Path

import trimesh
import yaml

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "models" / "reference" / "vaz2101.yaml"
OUT = ROOT / "docs" / "assets" / "models" / "vaz2101_package.glb"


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


if __name__ == "__main__":
    main()
