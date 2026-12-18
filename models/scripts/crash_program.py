"""Глава 3.5, дополнение. Как «программируют» смятие: инициаторы, длина складки, лестница сил.

1. Длина полуволны складки тонкостенной трубы — по теории складывания: H ≈ 0,983·c^(2/3)·t^(1/3).
   По ней ставят выштамповки (инициаторы) — там, где должна начаться первая складка.
2. Пик силы идеальной трубы без инициатора — верхняя оценка: всё сечение течёт, σт·A.
3. Лестница сил переднего свеса: каждая ступень должна начинать мяться раньше следующей.
4. Стойка B с мягкой зоной: пластический момент твёрдой и мягкой части.
5. Рисунок выштамповок: docs/assets/img/crash-program.svg.

    python models/scripts/crash_program.py
"""
import contextlib
import io
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
with contextlib.redirect_stdout(io.StringIO()):
    import crash as C  # noqa: E402

P = C.P
CD = json.loads((ROOT / "docs" / "assets" / "data" / "crash.json").read_text(encoding="utf-8"))
SEC = CD["decision"]["sections"]
V = 56 / 3.6
S0 = C.sigma0()
SY = C.MAT["sigma_y"]
TRIG = 1.3            # пик с инициатором — не выше 1,3 средней силы (цель настройки, оценка)
OSC = 1.3             # колебания силы при складывании — до 1,3 средней (оценка)


def half_wave(b, h, t):
    c = (b + h) / 2
    return 0.983 * c ** (2 / 3) * t ** (1 / 3)


def area(b, h, t):
    return b * h - (b - 2 * t) * (h - 2 * t)


def rate(b, h, t):
    return C.crush_force(b, h, t, S0, V) / C.crush_force(b, h, t, S0)


def main():
    out = {}
    fr = P["front"]
    print("=== 1. Длина складки и место инициаторов ===")
    tubes = [("коробка", SEC["crash_box"], fr["crash_box"]),
             ("лонжерон перед мотором", SEC["front_rail"], None),
             ("лонжерон у мотора", SEC["front_rail_rear"], None)]
    rows = []
    for name, (b, h, t), L in tubes:
        H = half_wave(b, h, t)
        Pm = C.crush_force(b, h, t, S0, V)
        Psq = SY * rate(b, h, t) * area(b, h, t)
        row = {"name": name, "b": b, "h": h, "t": t, "H": H, "Pm": Pm / 1000, "Psq": Psq / 1000, "ratio": Psq / Pm}
        if L:
            stroke = P["stroke_eff"] * L
            row["stroke"] = stroke
            row["folds"] = stroke / (2 * H)
        rows.append(row)
        extra = f"; ход {row['stroke']:.0f} мм из {L} — {row['folds']:.1f} складки по 2H" if L else ""
        print(f"  {name:<24} {b}×{h}×{t}: полуволна H = {H:4.1f} мм, складка 2H = {2 * H:4.1f} мм{extra}")
        print(f"  {'':<24} средняя сила {Pm / 1000:5.1f} кН; без инициатора пик до σт·A = {Psq / 1000:5.0f} кН "
              f"({Psq / Pm:.1f} средней, верхняя оценка)")
    out["tubes"] = rows
    cb = rows[0]
    m = P["masses"]["heavy"]["kg"]
    for n, lab in ((2, "удар в стену, две коробки"), (1, "ремонтный удар, одна коробка")):
        g_no = n * cb["Psq"] * 1000 / m / 9.81
        g_tr = n * TRIG * cb["Pm"] * 1000 / m / 9.81
        print(f"  всплеск в начале удара ({lab}, {m} кг): без инициатора до {g_no:4.1f} g, с инициатором {g_tr:4.1f} g")
    out["spike"] = {"no": 2 * cb["Psq"] * 1000 / m / 9.81, "trig": 2 * TRIG * cb["Pm"] * 1000 / m / 9.81}
    print(f"  крепление коробки к лонжерону считают на пик: {cb['Psq']:.0f} кН без инициатора против "
          f"{TRIG * cb['Pm']:.0f} кН с ним")

    print("\n=== 2. Лестница сил (на одну сторону, удар в стену 56 км/ч) ===")
    ap = SEC["apron"]
    apron = P["apron_factor"] * C.crush_force(*ap, S0, V) / 1000
    stages = [("балка бампера, пена", fr["bumper_force"] / 2, None),
              ("коробка", cb["Pm"], cb["Psq"]),
              ("лонжерон перед мотором + брызговик", rows[1]["Pm"] + apron, rows[1]["Psq"]),
              ("лонжерон у мотора + брызговик + подрамник", rows[2]["Pm"] + apron + CD["decision"]["subframe"], None)]
    lad = []
    for i, (name, Fm, Fsq) in enumerate(stages):
        onset = TRIG * Fm
        lad.append({"name": name, "Fm": Fm, "onset": onset, "peak_folding": OSC * Fm, "Fsq": Fsq})
    for i, s in enumerate(lad):
        nxt = lad[i + 1] if i + 1 < len(lad) else None
        if nxt and i > 0:
            margin = nxt["onset"] / s["peak_folding"] - 1
            s["margin"] = margin
            tail = f"; пики складок до {s['peak_folding']:5.0f} кН, следующая ступень стартует при {nxt['onset']:5.0f} кН → запас {margin * 100:+4.0f} %"
        else:
            tail = ""
        print(f"  {i + 1}. {s['name']:<42} средняя {s['Fm']:5.0f} кН{tail}")
    out["ladder"] = lad
    wrong = lad[2]["onset"] < cb["Psq"]
    out["wrong_order"] = {"cb_no_trigger": cb["Psq"], "rail_trigger": lad[2]["onset"], "rail_first": wrong}
    print(f"  ошибка настройки: инициатор есть у лонжерона, но не у коробки — коробка стартует при {cb['Psq']:.0f} кН, "
          f"лонжерон при {lad[2]['onset']:.0f} кН → {'первым мнётся лонжерон' if wrong else 'порядок сохраняется'}")
    print(f"  (старт ступени с инициатором — {TRIG} средней силы, пики складок — до {OSC} средней: оценки)")

    print("\n=== 3. Стойка B с мягкой зоной (горячая штамповка с разным охлаждением) ===")
    bp = P["side"]["b_pillar"]
    hard, soft = 1100, 500
    Mh = C.plastic_moment(bp["b"], bp["h"], bp["t"], hard)
    Ms = C.plastic_moment(bp["b"], bp["h"], bp["t"], soft)
    print(f"  сечение {bp['b']}×{bp['h']}×{bp['t']}: твёрдая часть σт {hard} МПа — Mp {Mh / 1e6:4.1f} кН·м; "
          f"мягкая σт {soft} МПа — {Ms / 1e6:4.1f} кН·м ({Ms / Mh:.2f})")
    print("  шарнир встаёт там, где Mp меньше: мягкая зона внизу назначает место изгиба ниже таза, твёрдый верх идёт целиком")
    out["pillar"] = {"Mh": Mh, "Ms": Ms, "hard": hard, "soft": soft}

    draw_svg(rows)
    path = ROOT / "docs" / "assets" / "data" / "crash_program.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nЗаписано: {path.relative_to(ROOT)}, docs/assets/img/crash-program.svg")


# ---------------- рисунок ----------------
def draw_svg(rows):
    cb = rows[0]
    H = cb["H"]
    L = P["front"]["crash_box"]
    b = cb["b"]
    k = 2.0                         # px на мм
    G, A, B_, R = "#8a8f98", "#ef6c00", "#1e88e5", "#d84315"
    W, Ht = 1060, 660
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {Ht}" font-family="Roboto, Arial, sans-serif" font-size="14">',
         f'<style>text{{fill:{G}}} .t{{font-size:16px;font-weight:600}} .ln{{fill:none;stroke:{G};stroke-width:2}}'
         f' .ac{{fill:{A};fill-opacity:.3;stroke:{A};stroke-width:2}} .bl{{fill:{B_};fill-opacity:.3;stroke:{B_};stroke-width:2}}'
         f' .rd{{fill:{R};fill-opacity:.3;stroke:{R};stroke-width:2}} .dim{{stroke:{G};stroke-width:1;stroke-dasharray:4 3}}</style>']
    # --- А. Коробка: вид сбоку с выштамповками
    x0, y0 = 90, 60
    s.append(f'<text x="20" y="{y0 - 28}" class="t">А. Коробка {b}×{cb["h"]}×{cb["t"]} мм: выштамповки на шаге складки</text>')
    s.append(f'<rect x="{x0}" y="{y0}" width="{L * k}" height="{b * k}" class="ln"/>')
    s.append(f'<text x="{x0 - 8}" y="{y0 + b * k / 2 + 5}" text-anchor="end">бампер</text>')
    s.append(f'<rect x="{x0 + L * k}" y="{y0 - 10}" width="8" height="{b * k + 20}" fill="{G}"/>')
    s.append(f'<text x="{x0 + L * k + 14}" y="{y0 + b * k / 2 - 4}">фланец</text><text x="{x0 + L * k + 14}" y="{y0 + b * k / 2 + 14}">на лонжерон</text>')
    for i, xb in enumerate((H, 3 * H)):
        cx = x0 + xb * k
        inward = i % 2 == 0
        top, side = ("ac", "bl") if inward else ("bl", "ac")
        dy = 14 if inward else -14
        s.append(f'<path d="M{cx - 14} {y0} Q{cx} {y0 + dy} {cx + 14} {y0}" class="{top}"/>')
        s.append(f'<path d="M{cx - 14} {y0 + b * k} Q{cx} {y0 + b * k - dy} {cx + 14} {y0 + b * k}" class="{top}"/>')
        s.append(f'<ellipse cx="{cx}" cy="{y0 + b * k / 2}" rx="8" ry="{b * k * 0.32}" class="{side}"/>')
    yb = y0 + b * k + 26
    for xa, xb_, lab in ((0, H, f"H = {H:.0f}"), (H, 3 * H, f"2H = {2 * H:.0f} мм")):
        s.append(f'<line x1="{x0 + xa * k}" x2="{x0 + xb_ * k}" y1="{yb}" y2="{yb}" class="dim"/>')
        s.append(f'<line x1="{x0 + xb_ * k}" x2="{x0 + xb_ * k}" y1="{yb - 8}" y2="{yb + 8}" class="dim"/>')
        s.append(f'<text x="{x0 + (xa + xb_) / 2 * k}" y="{yb + 20}" text-anchor="middle">{lab}</text>')
    # сечение
    sx, sy, a_ = 600, 60, 120
    s.append(f'<text x="{sx - 20}" y="{sy - 28}" class="t">Сечение по выштамповке</text>')
    d = 14
    s.append(f'<path d="M{sx} {sy} L{sx + a_ / 2 - 22} {sy} Q{sx + a_ / 2} {sy + d} {sx + a_ / 2 + 22} {sy} L{sx + a_} {sy} '
             f'L{sx + a_} {sy + a_ / 2 - 22} Q{sx + a_ + d} {sy + a_ / 2} {sx + a_} {sy + a_ / 2 + 22} L{sx + a_} {sy + a_} '
             f'L{sx + a_ / 2 + 22} {sy + a_} Q{sx + a_ / 2} {sy + a_ - d} {sx + a_ / 2 - 22} {sy + a_} L{sx} {sy + a_} '
             f'L{sx} {sy + a_ / 2 + 22} Q{sx - d} {sy + a_ / 2} {sx} {sy + a_ / 2 - 22} Z" class="ln"/>')
    for j, t in enumerate(["сверху и снизу — внутрь,", "по бокам — наружу;", "у следующей пары наоборот.",
                           "Так задают симметричную", "складку и её место"]):
        s.append(f'<text x="{sx + a_ + 30}" y="{sy + 18 + 20 * j}">{t}</text>')
    # --- Б. Складки после удара
    k2 = 1.3
    y1 = 330
    s.append(f'<text x="20" y="{y1 - 28}" class="t">Б. После удара: складки по 2H, смято {cb["stroke"]:.0f} из {L} мм</text>')
    s.append(f'<rect x="{x0}" y="{y1}" width="{L * k2}" height="{b * k2}" class="dim" fill="none"/>')
    rest = (L - cb["stroke"]) * k2
    xs = x0 + L * k2 - rest
    n = max(4, round(cb["stroke"] / H))
    top, bot = [], []
    for i in range(n + 1):
        x = xs + rest * i / n
        dy = 10 if i % 2 else 0
        top.append(f"{x:.1f},{y1 - dy}")
        bot.append(f"{x:.1f},{y1 + b * k2 + dy}")
    s.append(f'<polyline points="{" ".join(top)}" class="ln" stroke-width="2.5"/>')
    s.append(f'<polyline points="{" ".join(bot)}" class="ln" stroke-width="2.5"/>')
    s.append(f'<line x1="{xs}" x2="{xs}" y1="{y1}" y2="{y1 + b * k2}" class="ln"/>')
    s.append(f'<rect x="{x0 + L * k2}" y="{y1 - 10}" width="8" height="{b * k2 + 20}" fill="{G}"/>')
    s.append(f'<text x="{x0 + L * k2 + 16}" y="{y1 + 40}">лонжерон цел —</text><text x="{x0 + L * k2 + 16}" y="{y1 + 60}">коробку меняют на болтах</text>')
    s.append(f'<text x="{x0}" y="{y1 + b * k2 + 30}">пунктир — коробка до удара</text>')
    # --- В. Стойка B с мягкой зоной
    xp, yp, hp = 600, 330, 280
    s.append(f'<text x="{xp - 20}" y="{yp - 28}" class="t">В. Стойка B: твёрдый верх, мягкий низ</text>')
    s.append(f'<path d="M{xp + 40} {yp} L{xp + 80} {yp} L{xp + 95} {yp + hp * 0.68} L{xp + 25} {yp + hp * 0.68} Z" class="rd"/>')
    s.append(f'<path d="M{xp + 25} {yp + hp * 0.68} L{xp + 95} {yp + hp * 0.68} L{xp + 105} {yp + hp} L{xp + 15} {yp + hp} Z" class="bl"/>')
    for j, t in enumerate(["закалён в штампе:", "предел текучести", "950–1700 МПа —", "держит форму у груди"]):
        s.append(f'<text x="{xp + 125}" y="{yp + 40 + 20 * j}">{t}</text>')
    for j, t in enumerate(["охлаждён медленнее:", "340–780 МПа, удлинение > 10 % —", "шарнир внизу, без трещин"]):
        s.append(f'<text x="{xp + 125}" y="{yp + hp * 0.75 + 20 * j}">{t.replace(">", "&gt;")}</text>')
    # --- Г. Лонжерон: ступени
    y2 = 540
    sc = 0.8
    s.append(f'<text x="20" y="{y2 - 24}" class="t">Г. Перёд: ступени толщины и инициаторы</text>')
    x = 20
    for name, ln, col in (("коробка 2,5", 150, A), ("лонжерон 2,5", 280, B_), ("у мотора 3,0", 150, R)):
        s.append(f'<rect x="{x}" y="{y2}" width="{ln * sc}" height="40" fill="{col}" fill-opacity=".3" stroke="{col}" stroke-width="2"/>')
        s.append(f'<text x="{x + ln * sc / 2}" y="{y2 + 25}" text-anchor="middle">{name}</text>')
        x += ln * sc
    for xi in (20 + 150 * sc + rows[1]["H"] * sc, 20 + 150 * sc + 3 * rows[1]["H"] * sc):
        s.append(f'<path d="M{xi - 9} {y2} Q{xi} {y2 + 11} {xi + 9} {y2}" class="ac"/>')
    s.append(f'<rect x="{x}" y="{y2 - 16}" width="10" height="72" fill="{G}"/><text x="{x + 16}" y="{y2 + 25}">щит</text>')
    s.append(f'<text x="20" y="{y2 + 72}">сила растёт от бампера к щиту: сначала мнётся то, что дешевле чинить</text>')
    s.append('</svg>')
    path = ROOT / "docs" / "assets" / "img" / "crash-program.svg"
    path.write_text("\n".join(s), encoding="utf-8")


if __name__ == "__main__":
    main()
