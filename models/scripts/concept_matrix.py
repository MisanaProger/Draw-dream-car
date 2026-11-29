"""Глава 1.4. Матрица решений: силовая установка и тип кузова.

1. Числовые критерии переводятся в оценки 1–5 линейно: лучший вариант — 5, худший — 1.
2. Итог варианта — взвешенная сумма, приведённая к 100 баллам.
3. Устойчивость: веса случайно меняются в 2 раза в обе стороны, считаем, как часто побеждает каждый вариант.
4. Пишет docs/assets/data/concept.json для виджета.

Запуск:  python models/scripts/concept_matrix.py
"""
import json
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
data = yaml.safe_load((ROOT / "models" / "project" / "concept.yaml").read_text(encoding="utf-8"))
RNG = np.random.default_rng(1970)
N_TRIALS = 20000


def scores(step, ok=None):
    """Оценки 1–5. Если задан ok, шкала числовых критериев строится только по допущенным вариантам."""
    opts = list(step["options"])
    out = {}
    for key, c in step["criteria"].items():
        v = np.array([c["values"][o] for o in opts], dtype=float)
        if c["kind"] == "number":
            ref = v[ok] if ok is not None else v
            best, worst = (ref.min(), ref.max()) if c["better"] == "low" else (ref.max(), ref.min())
            s = np.clip(1 + 4 * (v - worst) / (best - worst), 1, 5)  # выбывшие варианты — не ниже 1
        else:
            s = v
        out[key] = s
    return opts, out


def total(opts, sc, weights):
    w = np.array([weights[k] for k in sc])
    m = np.array([sc[k] for k in sc])          # критерии × варианты
    return (w @ m) / (5 * w.sum()) * 100


def check_constraints(step, opts):
    """Варианты, нарушающие жёсткие требования ТЗ, выбывают до подсчёта баллов."""
    ok = np.ones(len(opts), dtype=bool)
    fails = {o: [] for o in opts}
    for c in step.get("constraints", []):
        for i, o in enumerate(opts):
            v = c["values"][o]
            bad = v > c["limit"] if c["better"] == "low" else v < c["limit"]
            if bad:
                ok[i] = False
                fails[o].append(f"{c['req']}: {v} при пороге {c['limit']}")
    return ok, fails


def robustness(opts, sc, weights, ok=None):
    keys = list(sc)
    base = np.array([weights[k] for k in keys], dtype=float)
    m = np.array([sc[k] for k in keys])
    wins = np.zeros(len(opts))
    for _ in range(N_TRIALS):
        w = base * np.exp(RNG.uniform(np.log(0.5), np.log(2.0), size=len(base)))
        t = w @ m
        if ok is not None:
            t = np.where(ok, t, -np.inf)
        wins[np.argmax(t)] += 1
    return wins / N_TRIALS


if __name__ == "__main__":
    export = {}
    for name, step in data["steps"].items():
        opts = list(step["options"])
        ok, fails = check_constraints(step, opts)
        renorm = bool(step.get("constraints"))
        opts, sc = scores(step, ok if renorm else None)
        weights = {k: c["weight"] for k, c in step["criteria"].items()}
        tot = total(opts, sc, weights)
        rob = robustness(opts, sc, weights, ok)
        print(f"\n=== {step['title']} (при условии: {step['fixed']}) ===")
        head = "".join(f"{step['options'][o][:14]:>16}" for o in opts)
        print(f"{'критерий':<42}{'вес':>4}{head}")
        for k, c in step["criteria"].items():
            row = "".join(f"{x:>16.1f}" for x in sc[k])
            print(f"{c['text'][:41]:<42}{c['weight']:>4}{row}")
        label = "баллы без денег, из 100" if "money" in step else "ИТОГ, баллов из 100"
        print(f"{label:<46}" + "".join(f"{x:>16.0f}" for x in tot))
        if "money" in step:
            mv = [step["money"]["values"][o] for o in opts]
            print(f"{step['money']['text'][:45]:<46}" + "".join(f"{x:>16.0f}" for x in mv))
            feas = [i for i in range(len(opts)) if ok[i]]
            best = min(feas, key=lambda i: mv[i])
            print(f"  по деньгам среди допущенных лучший: «{step['options'][opts[best]]}»")
            for i in feas:
                if i != best:
                    print(f"  «{step['options'][opts[i]]}»: дороже на {mv[i] - mv[best]} % цены машины за 5 лет, "
                          f"но выигрывает {tot[i] - tot[best]:.0f} баллов по остальным критериям")
        if "money" not in step:
            print(f"{'побед при случайных весах':<46}" + "".join(f"{x:>16.0%}" for x in rob))
        else:
            b = step["money"]["breakeven"]
            fuel_p = b["km"] / 100 * b["petrol_l"] * b["p92"] / 1e6            # млн сум
            fuel_b = lambda pg: b["km"] / 100 * (b["gas_share"] * b["gas_m3"] * pg + (1 - b["gas_share"]) * b["petrol_l"] * b["p92"]) / 1e6
            prem = b["premium"] * b["price"]
            be_prem = (fuel_p - fuel_b(b["pgas"])) / b["price"]
            be_gas = (fuel_p - prem - (1 - b["gas_share"]) * b["km"] / 100 * b["petrol_l"] * b["p92"] / 1e6) \
                / (b["km"] / 100 * b["gas_share"] * b["gas_m3"] / 1e6)
            be_km = prem / ((fuel_p - fuel_b(b["pgas"])) / b["km"])
            n = lambda x: f"{x:,.0f}".replace(",", " ")
            print(f"  запас прочности: метан выгоден, пока доплата меньше {be_prem:.0%} цены машины "
                  f"или метан дешевле {n(be_gas)} сум/м³ (сейчас {n(b['pgas'])}); окупаемость доплаты — {n(be_km)} км")
        for o in opts:
            if fails[o]:
                print(f"  выбывает «{step['options'][o]}»: " + "; ".join(fails[o]))
        export[name] = {
            "title": step["title"], "fixed": step["fixed"],
            "options": [{"id": o, "text": step["options"][o]} for o in opts],
            "criteria": [{"id": k, "text": c["text"], "weight": c["weight"], "note": c["note"],
                          "scores": [round(float(x), 2) for x in sc[k]]} for k, c in step["criteria"].items()],
            "robustness": [round(float(x), 3) for x in rob],
            "money": ({"text": step["money"]["text"], "values": [step["money"]["values"][o] for o in opts]}
                      if "money" in step else None),
            "method": step.get("method"),
            "fails": [fails[o] for o in opts],
        }
    out = ROOT / "docs" / "assets" / "data" / "concept.json"
    out.write_text(json.dumps(export, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {out.relative_to(ROOT)}")
