"""Глава 1.2. Проверка технического задания.

1. Каждое требование полное: цель, порог, статус, источник, способ проверки, системы.
2. Ссылки на scenarios.yaml указывают на существующие ключи.
3. Производные числа: какая мощность и какие баллоны нужны, чтобы требования выполнялись.
4. QFD: какие инженерные величины важнее всего для клиента. Результат пишется
   в docs/assets/data/qfd.json — его читает виджет на сайте.

Запуск:  python models/scripts/requirements_check.py
"""
import json
import math
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "models" / "project"
tz = yaml.safe_load((PROJECT / "requirements.yaml").read_text(encoding="utf-8"))
sc = yaml.safe_load((PROJECT / "scenarios.yaml").read_text(encoding="utf-8"))

G = 9.81
REQUIRED = ["id", "text", "target", "threshold", "status", "source", "verify", "systems"]
STATUSES = {"закон", "решение", "оценка"}


# ---------- 1–2. Полнота и ссылки ----------
def check_requirements():
    errors = []
    ids = [r["id"] for r in tz["requirements"]]
    for dup, n in Counter(ids).items():
        if n > 1:
            errors.append(f"{dup}: id повторяется")
    for r in tz["requirements"]:
        for field in REQUIRED:
            if field not in r:
                errors.append(f"{r.get('id', '?')}: нет поля {field}")
        if r.get("status") not in STATUSES:
            errors.append(f"{r['id']}: статус «{r.get('status')}» не из {sorted(STATUSES)}")
        for s in r.get("systems", []):
            if s not in tz["systems"]:
                errors.append(f"{r['id']}: неизвестная система «{s}»")
        src = r.get("source", "")
        if src.startswith("scenarios.yaml#"):
            node = sc
            for key in src.split("#", 1)[1].split(";")[0].split()[0].split("."):
                if not isinstance(node, dict) or key not in node:
                    errors.append(f"{r['id']}: в scenarios.yaml нет ключа {src}")
                    break
                node = node[key]
    return errors


# ---------- 3. Производные числа ----------
def air_density(h_m, t_c):
    """Плотность воздуха по стандартной атмосфере для высоты h и температуры t."""
    p = 101325 * (1 - 2.25577e-5 * h_m) ** 5.25588
    return p / (287.05 * (t_c + 273.15))


def road_power_kw(m, v_kmh, grade, cxa, f, rho, eta):
    """Мощность на маховике для движения с постоянной скоростью на подъёме."""
    v = v_kmh / 3.6
    a = math.atan(grade)
    force = m * G * (f * math.cos(a) + math.sin(a)) + 0.5 * rho * cxa * v**2
    return force * v / eta / 1000


def vmax_kmh(p_kw, m, cxa, f, rho, eta):
    lo, hi = 30.0, 300.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if road_power_kw(m, mid, 0, cxa, f, rho, eta) < p_kw else (lo, mid)
    return lo


# Допущения для нашей машины (оценка; уточняются в главах 1.4, 3.3, 5.1)
F_ROLL, ETA = 0.012, 0.90
M_FULL = 1600                    # полная масса, кг
GAS_FACTOR = 96 / 106            # метан/бензин по мощности (Vesta CNG)
RHO_REF = 99000 / (287.05 * 298.15)  # условия, к которым приводят паспортную мощность
M3_PER_L = 22 / 90               # м³ метана на литр баллона (Vesta CNG)
ACC_A, ACC_B = 276, -0.76        # t(0–100) = A·(кВт/т)^B по трём машинам бенчмарка (оценка)


def derived():
    out = {}
    req = {r["id"]: r for r in tz["requirements"]}
    CXA = req["R-AERO-01"]["target"]["value"]

    # Проверка метода на эталоне 2101: максимальная скорость
    v2101 = vmax_kmh(64 * 0.7355, 955 + 150, 0.99, 0.015, air_density(0, 15), ETA)
    out["2101: Vmax по тяговому балансу, км/ч (паспорт 142)"] = round(v2101)
    out["2101: разгон по корреляции бенчмарка, с (паспорт 20)"] = round(ACC_A * (64 * 0.7355 / 0.955) ** ACC_B, 1)

    # R-PERF-02: перевал
    rho_pass = air_density(sc["design_envelope"]["altitude_max_m"]["value"], 35)
    p_pass = road_power_kw(M_FULL, req["R-PERF-02"]["target"]["value"], 0.07, CXA, F_ROLL, rho_pass, ETA)
    out["перевал: плотность воздуха, кг/м³"] = round(rho_pass, 3)
    out["перевал: мощность на маховике, кВт"] = round(p_pass, 1)
    out["перевал: паспортная мощность на бензине, кВт"] = round(p_pass / (rho_pass / RHO_REF) / GAS_FACTOR, 1)

    # R-PERF-03: максимальная скорость (масса с водителем и пассажиром)
    out["Vmax: нужная мощность, кВт"] = round(
        road_power_kw(1300, req["R-PERF-03"]["target"]["value"], 0, CXA, F_ROLL, air_density(0, 15), ETA), 1)

    # R-PERF-01: разгон — по корреляции, с массой версии с метаном
    m_kg = req["R-MASS-01"]["target"]["value"]
    pw_petrol = (req["R-PERF-01"]["target"]["value"] / ACC_A) ** (1 / ACC_B)
    pw_gas = (req["R-PERF-01"]["threshold"]["value"] / ACC_A) ** (1 / ACC_B)
    out["разгон: мощность на бензине, кВт"] = round(pw_petrol * (m_kg + 75) / 1000, 1)
    out["разгон: на метане → паспорт на бензине, кВт"] = round(pw_gas * (m_kg + 75) / 1000 / GAS_FACTOR, 1)

    # R-ECO-02: баллоны
    q = 7.1  # м³/100 км, порог расхода метана
    v_m3 = req["R-ECO-02"]["target"]["value"] * q / 100
    out["метан: газа на запас хода, м³"] = round(v_m3, 1)
    out["метан: геометрический объём баллонов, л"] = round(v_m3 / M3_PER_L)

    # R-SAF-01: норма Правил ООН № 13-H
    v = 100
    out["тормоза: предел по R13-H, м"] = round(0.1 * v + 0.0060 * v**2)
    out["тормоза: замедление для цели 42 м, м/с²"] = round((v / 3.6) ** 2 / 2 / req["R-SAF-01"]["target"]["value"], 2)
    return out


# ---------- 4. QFD ----------
def qfd():
    q = tz["qfd"]
    score = {m: 0 for m in q["metrics"]}
    for n, rel in q["relations"].items():
        for m, r in rel.items():
            score[m] += q["needs"][n]["weight"] * r
    total = sum(score.values())
    ranking = sorted(score.items(), key=lambda kv: -kv[1])
    data = {
        "needs": [{"id": k, **v} for k, v in q["needs"].items()],
        "metrics": [{"id": k, **v} for k, v in q["metrics"].items()],
        "relations": q["relations"],
    }
    out = ROOT / "docs" / "assets" / "data" / "qfd.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return ranking, total


if __name__ == "__main__":
    errs = check_requirements()
    reqs = tz["requirements"]
    print(f"Требований: {len(reqs)}; по статусу:",
          dict(Counter(r["status"] for r in reqs)))
    print("Ошибок нет" if not errs else "\n".join("ОШИБКА " + e for e in errs))

    print("\nРаскладка по системам (сколько требований касается системы):")
    for s, n in Counter(s for r in reqs for s in r["systems"]).most_common():
        print(f"  {s:<24}{n}")

    print("\nПроизводные числа:")
    for k, v in derived().items():
        print(f"  {k:<54}{v}")

    ranking, total = qfd()
    names = tz["qfd"]["metrics"]
    print("\nQFD — важность инженерных величин:")
    for m, s in ranking:
        print(f"  {names[m]['text']:<26}{s:>4}{s / total:>7.0%}")
    raise SystemExit(1 if errs else 0)
