"""Глава 2.3. Платформа: несущий кузов, каркас или чужая платформа.

1. Почему кузов жёсткий: открытый и замкнутый профиль (формула Бредта), кузов как «дырявая труба».
2. Порог у энергетического отсека: выдержит ли он полную массу на яме.
3. Стоимость кузова от выпуска: переменная часть + оснастка / выпуск, пять технологий.
4. Где технологии меняются местами; проверка на выводах исследований.
5. Выбор для малой серии и путь к массовой.
6. Эталон 2101: почему ВАЗ штамповал.

Запуск:  python models/scripts/platform_cost.py
Пишет docs/assets/data/platform.json для виджета «Стоимость кузова от выпуска».
"""
import json
import math
from pathlib import Path

import yaml

sp = lambda x: f"{x:,.0f}".replace(",", " ")     # 1 106 305

ROOT = Path(__file__).resolve().parents[2]
P = yaml.safe_load((ROOT / "models" / "project" / "platform.yaml").read_text(encoding="utf-8"))
L = json.loads((ROOT / "docs" / "assets" / "data" / "layout.json").read_text(encoding="utf-8"))
B = yaml.safe_load((ROOT / "models" / "project" / "budgets.yaml").read_text(encoding="utf-8"))
ST, SL, OPT, EC, R1 = P["stiffness"], P["sill"], P["options"], P["economics"], P["reference_2101"]
G = 9.81
WB = L["wb"]


# ---------- 1. Жёсткость ----------
def j_open(h, b, t):
    """Тонкостенный открытый профиль: J = Σ b·t³/3, мм⁴."""
    return (h + 2 * b) * t ** 3 / 3


def j_closed(w, h, t):
    """Замкнутый тонкостенный контур (Бредт): J = 4·A²·t / периметр, мм⁴."""
    return 4 * (w * h) ** 2 * t / (2 * (w + h))


def k_knm_deg(J, length=WB):
    """Крутильная жёсткость стержня длиной length: G·J/L, кН·м/°."""
    return ST["G_mpa"] * J / length / 1e6 * math.pi / 180   # Н·мм/рад → кН·м/рад → кН·м/°


# ---------- 2. Порог ----------
def sill_check():
    b, h, t = SL["b"], SL["h"], SL["t"]
    I = (b * h ** 3 - (b - 2 * t) * (h - 2 * t) ** 3) / 12
    W = I / (h / 2)
    m_full = max(v["laden"] for v in L["variants"].values())
    q = SL["load_g"] * m_full * G / 2 / WB             # Н/мм на один порог
    M = q * WB ** 2 / 8
    sigma = M / W
    defl = 5 * (m_full * G / 2 / WB) * WB ** 4 / (384 * ST["E_mpa"] * I)   # прогиб от 1 g
    mass = (2 * (b + h) * t) * WB * 7.85e-6
    return {"I": I, "W": W, "M": M, "sigma": sigma, "sf": SL["yield_mpa"] / sigma, "defl": defl,
            "m_full": m_full, "mass": mass}


# ---------- 3–4. Стоимость ----------
def unit_cost(o, per_year, years=EC["years"]):
    """Стоимость кузова на машину, тыс. ₽."""
    return o["var"] + o["invest"] * 1e6 / (per_year * years)


def crossover(a, b, years=EC["years"]):
    """Выпуск в год, при котором a и b стоят одинаково (None — не пересекаются)."""
    dv = OPT[b]["var"] - OPT[a]["var"]
    di = OPT[a]["invest"] - OPT[b]["invest"]
    if dv * di <= 0:
        return None
    return di * 1e6 / (dv * years)


def budget_limit():
    """Сколько оснастки платформа может себе позволить: доля бюджета разработки гл. 1.5."""
    c = B["cost"]
    price = 1.9
    full = price / (1 + c["vat"]) / (1 + c["dealer_margin"]) / (1 + c["maker_margin"])
    N = c["volume_per_year"] * c["years"]
    fixed = [(v, (full - v) * N / 1000) for v in c["variable_cost_mln"]]
    return [(v, f, f * EC["platform_share"]) for v, f in fixed]


if __name__ == "__main__":
    print("=== 1. Жёсткость: открытый и замкнутый профиль ===")
    ch = ST["channel"]
    jo = j_open(ch["h"], ch["b"], ch["t"])
    jc = j_closed(ch["h"] - ch["t"], ch["b"] - ch["t"], ch["t"])
    print(f"  швеллер {ch['h']}×{ch['b']}×{ch['t']} мм: J = {sp(jo)} мм⁴")
    print(f"  тот же металл, замкнутая труба {ch['h']}×{ch['b']}: J = {sp(jc)} мм⁴ — в {sp(jc / jo)} раз больше")
    print(f"  рама из двух швеллеров длиной {WB} мм: {k_knm_deg(2 * jo) * 1000:.1f} Н·м/° (без учёта поперечин)")
    print(f"  рама из двух таких труб: {k_knm_deg(2 * jc):.2f} кН·м/°")
    c = ST["cell"]
    jcell = j_closed(c["w"], c["h"], c["t_eq"])
    kcell = k_knm_deg(jcell)
    lo, hi = ST["target_range"]
    print(f"  салон как замкнутая труба {c['w']}×{c['h']} мм, стенка {c['t_eq']} мм: {sp(kcell)} кН·м/°")
    print(f"  у настоящих легковых {lo}–{hi} кН·м/°: проёмы дверей и стёкол «съедают» в {kcell / hi:.0f}–{kcell / lo:.0f} раз")
    print(f"  проёмы — разрывы трубы; жёсткость держат рамки проёмов, пороги, стойки и узлы их стыков")

    print("\n=== 2. Порог рядом с отсеком ===")
    s = sill_check()
    print(f"  сечение {SL['b']}×{SL['h']}×{SL['t']} мм: I = {s['I'] / 1e6:.2f}·10⁶ мм⁴, W = {s['W'] / 1e3:.0f}·10³ мм³,"
          f" масса пары порогов {2 * s['mass']:.0f} кг")
    print(f"  полная масса {s['m_full']} кг, {SL['load_g']} g, половина на порог, опоры на осях:"
          f" M = {s['M'] / 1e6:.1f} кН·м, σ = {s['sigma']:.0f} МПа, запас до текучести {s['sf']:.1f}")
    print(f"  прогиб порога посередине от 1 g: {s['defl']:.2f} мм — если пол не работает вместе с порогами")

    print("\n=== 3. Стоимость кузова в белом от выпуска ===")
    vols = [1000, 3000, 10000, 20000, 50000, 100000, 300000]
    print(f"  {'технология':<40}{'оснастка':>9}{'масса':>7}" + "".join(f"{v // 1000:>7}k" for v in vols))
    for k, o in OPT.items():
        print(f"  {o['text']:<40}{o['invest']:>7.1f}млрд{o['mass']:>5}кг" +
              "".join(f"{unit_cost(o, v):>8.0f}" for v in vols))
    print("  (тыс. ₽ на кузов при выпуске N машин в год, оснастка списывается за 5 лет)")

    print("\n=== 4. Где технологии меняются местами ===")
    for a, b in (("stamped", "alu"), ("stamped", "tube"), ("stamped", "soft"), ("soft", "tube"), ("tube", "alu"),
                 ("tube", "donor")):
        x = crossover(a, b)
        s_ = f"{sp(x)} машин в год" if x else "не пересекаются"
        print(f"  {OPT[a]['text']} = {OPT[b]['text']}: {s_}")
    x = crossover("stamped", "alu")
    print(f"  проверка: исследования дают «алюминиевый каркас дешевле стали ниже ~20 тыс. в год» — модель {x / 1000:.0f} тыс.")
    best = {}
    for v in vols:
        best[v] = min(OPT, key=lambda k: unit_cost(OPT[k], v))
    print("  дешевле всех: " + "; ".join(f"{v // 1000}k — {OPT[k]['text']}" for v, k in best.items()))

    print("\n=== 5. Выбор для малой серии ===")
    lim = budget_limit()
    for v, f, pl in lim:
        print(f"  переменная себестоимость {v} млн ₽ → бюджет разработки {f:.1f} млрд, платформе можно {pl:.2f} млрд")
    limit = lim[1][2]                       # средний сценарий: переменная себестоимость 1,1 млн ₽
    base = OPT["stamped"]["mass"]
    n = EC["volume"]
    print(f"  {'технология':<40}{'на машину':>10}{'оснастка':>10}{'масса':>8}  проходит при 1,0 / 1,1 / 1,2 млн ₽")
    rows = []
    for k, o in OPT.items():
        ok = o["invest"] <= limit
        rows.append((k, unit_cost(o, n), ok))
        marks = " / ".join("да" if o["invest"] <= pl + 1e-9 else "нет" for _, _, pl in lim)
        print(f"  {o['text']:<40}{unit_cost(o, n):>8.0f} т{o['invest']:>8.1f}млрд{o['mass'] - base:>+6}кг  {marks}")
    xm = crossover("stamped", "tube")
    print(f"  переход на штамповку выгоден с {sp(xm)} машин в год")
    xd = crossover("tube", "donor")
    print(f"  чужая платформа дешевле каркаса при выпуске меньше {sp(xd)} машин в год")

    print("\n=== 6. Эталон 2101 ===")
    for k in ("stamped", "tube", "alu"):
        print(f"  {OPT[k]['text']} при {sp(R1['volume'])} в год: {unit_cost(OPT[k], R1['volume']):.0f} тыс. ₽")

    out = {"options": OPT, "years": EC["years"], "volume": n, "mass_volume": EC["mass_volume"], "limit": round(limit, 2),
           "vaz": R1["volume"], "cross_alu": round(x), "cross_tube": round(xm)}
    path = ROOT / "docs" / "assets" / "data" / "platform.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}")
