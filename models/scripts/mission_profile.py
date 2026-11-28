"""Глава 1.1. Профиль эксплуатации: из долей пробега — доли времени, часы и ресурс.

Запуск:  python models/scripts/mission_profile.py
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
data = yaml.safe_load((ROOT / "models" / "project" / "scenarios.yaml").read_text(encoding="utf-8"))

profile = data["mission_profile"]
LABELS = {"city": "город", "highway": "трасса", "mountain_and_rough": "горы и плохие дороги"}


def n(x):
    """Число с пробелом между разрядами."""
    return f"{x:,.0f}".replace(",", " ")

life_years = data["design_envelope"]["service_life_years"]["value"]

for key, persona in data["personas"].items():
    km = persona["annual_km"]["value"]
    hours = {mode: km * p["distance_share"] / p["avg_speed_kmh"] for mode, p in profile.items()}
    total_h = sum(hours.values())
    print(f"\n{persona['name']} — {n(km)} км/год")
    print(f"{'режим':<22}{'пробег, км':>12}{'часы':>8}{'доля времени':>14}")
    for mode, p in profile.items():
        print(f"{LABELS[mode]:<22}{n(km * p['distance_share']):>12}{hours[mode]:>8.0f}{hours[mode] / total_h:>14.0%}")
    print(f"всего за год: {total_h:.0f} ч, средняя скорость {km / total_h:.1f} км/ч")
    print(f"за {life_years} лет: {n(km * life_years)} км, {n(total_h * life_years)} моточасов")
