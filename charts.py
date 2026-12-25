"""Chart primitives: HTML and inline SVG, no library.

Every plot has a fixed height and fills the width it is given. Bars, bands, ticks and
labels are HTML placed in percent; lines and dots are SVG stretched to the same box
with strokes that don't scale. So type and line weight stay the same on a phone and
on a wide screen, and nothing moves while the page loads.

Conventions: hairline grid, one y-axis per chart (two measures get two charts), a
tooltip on every mark through data-tip, and the numbers in the aria-label of weekly
charts. Colours are classes; the stylesheet (assets/page.css) decides them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from html import escape
from typing import Callable, Sequence

Fmt = Callable[[float], str]


# --------------------------------------------------------------------------
# scales
# --------------------------------------------------------------------------
def pct(v: float, lo: float, hi: float) -> float:
    """Where v sits between lo and hi, in percent, kept inside the plot."""
    return min(max((v - lo) / ((hi - lo) or 1) * 100, 0.0), 100.0)


def nice_max(hi: float, n: int = 4) -> tuple[float, float]:
    """A round top for an axis from zero with n steps: (top, step)."""
    if hi <= 0:
        return 1.0, 1.0 / n
    raw = hi / n
    base = 10.0 ** math.floor(math.log10(raw))
    step = next((base * m for m in (1, 2, 2.5, 5, 10) if base * m >= raw - 1e-12), base * 10)
    return step * n, step


def nice_ticks(lo: float, hi: float, n: int = 3,
               steps: Sequence[float] | None = None) -> tuple[float, float, list[float]]:
    """Round tick positions covering [lo, hi]: returns widened lo, hi and the ticks.
    `steps` lists acceptable step sizes (e.g. 5/10/15/30 s for paces)."""
    span = max(hi - lo, 1e-9)
    if steps is None:
        base = 10.0 ** math.floor(math.log10(span / n))
        steps = [base * m for m in (1, 2, 2.5, 5, 10)]
    step = next((st for st in sorted(steps) if span / st <= n + 0.5), max(steps))
    lo2 = math.floor(lo / step) * step
    hi2 = math.ceil(hi / step) * step
    ticks, v = [], lo2
    while v <= hi2 + 1e-9:
        ticks.append(round(v, 6))
        v += step
    return lo2, hi2, ticks


# --------------------------------------------------------------------------
# gauges: one value against its zones
# --------------------------------------------------------------------------
def gauge(value: float | None, zones: Sequence[tuple[float, float, str]], lo: float, hi: float,
          status: str = "neutral", fill: bool = False, extra: float = 0.0,
          marks: Sequence[tuple[float, str]] = ()) -> str:
    """A track with green / amber / red zones and the value on it.

    fill=False puts a needle on the scale (a reading: heart rate, HRV); fill=True
    fills from the left (an amount that grows: km, hours). The zone the value sits
    in lights up only when the value is judged that way, so a week still in progress
    doesn't glow red. `extra` is a red stretch after the fill (km over the cap)."""
    out = []
    for a, b, st in zones:
        x0, x1 = pct(a, lo, hi), pct(min(b, hi), lo, hi)
        if x1 - x0 < 0.05:
            continue
        on = value is not None and st == status and a - 1e-9 <= value <= b + 1e-9
        out.append(f'<i class="z z-{st}{" on" if on and not fill else ""}" style="left:{x0:.1f}%;width:{x1 - x0:.1f}%"></i>')
    if value is not None:
        x = pct(value, lo, hi)
        if fill:
            out.append(f'<i class="fill" style="width:{x:.1f}%"></i>')
            if extra > 0:
                out.append(f'<i class="fill-over" style="left:{x:.1f}%;width:{pct(value + extra, lo, hi) - x:.1f}%"></i>')
        else:
            out.append(f'<i class="needle" style="left:{x:.1f}%"></i>')
    ticks = "".join(f'<span style="left:{pct(v, lo, hi):.1f}%">{escape(t)}</span>' for v, t in marks)
    return (f'<span class="gauge{" amount" if fill else ""}" aria-hidden="true"><span class="track">{"".join(out)}</span>'
            f'{f"<span class=gt>{ticks}</span>" if ticks else ""}</span>')


def pips(states: Sequence[str], total: int = 0) -> str:
    """One mark per counted thing, padded with empty ones up to the goal."""
    marks = [f'<i class="pip p-{s}"></i>' for s in states]
    marks += ['<i class="pip"></i>'] * max(total - len(marks), 0)
    return f'<span class="pips" aria-hidden="true">{"".join(marks)}</span>'


# --------------------------------------------------------------------------
# the frame every chart shares
# --------------------------------------------------------------------------
def _frame(body: str, ticks: Sequence[tuple[float, str]], xlabels: Sequence[tuple[float, str]],
           label: str, height: int, cls: str = "") -> str:
    """ticks and xlabels are (percent, text)."""
    yt = "".join(f'<i class="gl" style="bottom:{p:.1f}%"></i><span class="yt" style="bottom:{p:.1f}%">{escape(t)}</span>'
                 for p, t in ticks)
    xt = "".join(f'<span style="left:{p:.1f}%">{escape(t)}</span>' for p, t in xlabels)
    return (f'<div class="plot {cls}" style="--h:{height}px" role="img" aria-label="{escape(label)}">'
            f'<div class="area">{yt}{body}</div><div class="xt">{xt}</div></div>')


# --------------------------------------------------------------------------
# weekly columns
# --------------------------------------------------------------------------
@dataclass
class Col:
    label: str
    tip: str
    bars: list[tuple[str, float]] = field(default_factory=list)   # (class, value), stacked upwards
    band: tuple[float, float] | None = None                       # the target band behind the column
    target: float | None = None                                   # ... or a single target line
    now: bool = False


def columns(cols: Sequence[Col], label: str, height: int = 170, every: int = 2) -> str:
    """Stacked columns with each week's own target behind them."""
    tops = [sum(v for _, v in c.bars) for c in cols] + [c.band[1] for c in cols if c.band] + [c.target or 0 for c in cols]
    top, step = nice_max(max(tops, default=1))
    out = []
    for c in cols:
        inner = ""
        if c.band and c.band[0] != c.band[1]:
            inner += (f'<i class="cb" style="bottom:{pct(c.band[0], 0, top):.1f}%;'
                      f'height:{pct(c.band[1], 0, top) - pct(c.band[0], 0, top):.1f}%"></i>')
        single = c.band[0] if c.band and c.band[0] == c.band[1] else c.target
        bars = [(k, v) for k, v in c.bars if v > 0]
        stack = "".join(f'<i class="br {k}" style="height:{pct(v, 0, top):.1f}%"></i>' for k, v in reversed(bars))
        inner += f'<span class="stack">{stack}</span>'
        if single:
            inner += f'<i class="tg" style="bottom:{pct(single, 0, top):.1f}%"></i>'
        out.append(f'<div class="col{" now" if c.now else ""}" data-tip="{escape(c.tip)}">{inner}</div>')
    n = len(cols)
    xl = [((i + 0.5) / n * 100, c.label) for i, c in enumerate(cols) if (n - 1 - i) % every == 0]
    text = label + ". " + "; ".join(c.tip.replace("\n", ", ") for c in cols)
    return _frame(f'<div class="cols">{"".join(out)}</div>', [(k * 25, f"{step * k:g}") for k in range(5)], xl, text, height)


# --------------------------------------------------------------------------
# days: x is a day index
# --------------------------------------------------------------------------
def _xy(i: float, v: float, n: int, lo: float, hi: float) -> tuple[float, float]:
    return i / max(n - 1, 1) * 100, 100 - pct(v, lo, hi)


def _line(vals: Sequence[float | None], n: int, lo: float, hi: float, cls: str) -> str:
    """A polyline split on missing values, so a gap stays a gap."""
    segs: list[list[str]] = [[]]
    for i, v in enumerate(vals):
        if v is None:
            segs.append([])
        else:
            x, y = _xy(i, v, n, lo, hi)
            segs[-1].append(f"{x:.2f} {y:.2f}")
    d = "".join("M" + "L".join(s) for s in segs if len(s) > 1)
    return f'<path class="ln {cls}" d="{d}"/>' if d else ""


def _dots(pts: Sequence[tuple[float, float]], n: int, lo: float, hi: float, cls: str) -> str:
    """Dots as zero-length strokes with round caps: they stay round in a stretched SVG."""
    d = "".join("M{:.2f} {:.2f}h.001".format(*_xy(i, v, n, lo, hi)) for i, v in pts)
    return f'<path class="pt {cls}" d="{d}"/>' if d else ""


def daily(n: int, xlabels: Sequence[tuple[int, str]], label: str,
          line: Sequence[float | None] = (), dots: Sequence[float | None] = (),
          late: Callable[[float], bool] | None = None,
          band: tuple[float, float] | None = None, ref: float | None = None,
          tips: Sequence[str] = (), fmt: Fmt = lambda v: f"{v:g}", height: int = 150,
          y_range: tuple[float, float] | None = None, ticks: Sequence[float] | None = None,
          steps: Sequence[float] | None = None, pad: float = 0.0, invert: bool = False) -> str:
    """Daily readings as faint dots, their running average as a line, and the normal
    or target range as a band; ref is a single dashed line. invert=True puts small values (a fast pace) at the top."""
    sgn = -1 if invert else 1
    vals = [v for v in [*line, *dots] if v is not None]
    if band:                                # a little air, so its edge isn't the axis
        air = (band[1] - band[0]) * 0.05
        vals += [band[0] - air, band[1] + air]
    if ref is not None:
        vals.append(ref)
    if y_range:
        lo, hi = y_range
        tv = list(ticks or [lo, (lo + hi) / 2, hi])
    elif vals:
        lo, hi, tv = nice_ticks(min(vals) - pad, max(vals) + pad, 3, steps)
    else:
        lo, hi, tv = 0.0, 1.0, []
    a, b = (-hi, -lo) if invert else (lo, hi)
    pos = lambda v: pct(sgn * v, a, b)
    body = ""
    if band:
        body += f'<i class="band" style="bottom:{pos(band[0]):.1f}%;height:{pos(band[1]) - pos(band[0]):.1f}%"></i>'
    if ref is not None:
        body += f'<i class="ref" style="bottom:{pos(ref):.1f}%"></i>'
    signed = lambda vs: [None if v is None else sgn * v for v in vs]
    svg = ""
    if dots:
        pts = [(i, v) for i, v in enumerate(dots) if v is not None]
        is_late = late or (lambda v: False)
        svg += _dots([(i, sgn * v) for i, v in pts if not is_late(v)], n, a, b, "raw")
        svg += _dots([(i, sgn * v) for i, v in pts if is_late(v)], n, a, b, "raw late")
    if line:
        svg += _line(signed(line), n, a, b, "main")
        last = next(((i, sgn * v) for i, v in reversed(list(enumerate(line))) if v is not None), None)
        if last:
            svg += _dots([last], n, a, b, "end")
    body += f'<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{svg}</svg>'
    w = 100 / max(n - 1, 1)
    body += "".join(f'<i class="hit" style="left:{i * w - w / 2:.2f}%;width:{w:.2f}%" data-tip="{escape(t)}"></i>'
                    for i, t in enumerate(tips) if t)
    return _frame(body, [(pos(v), fmt(v)) for v in tv],
                  [(i / max(n - 1, 1) * 100, t) for i, t in xlabels], label, height)


def scatter(n: int, pts: Sequence[tuple[int, float, bool, str]], fit: tuple[float, float] | None,
            xlabels: Sequence[tuple[int, str]], label: str, fmt: Fmt, height: int = 170,
            invert: bool = False) -> str:
    """Dots per run and the trend over the ones that count: pts are (day, value,
    counts, tooltip). Excluded ones are drawn hollow and grey."""
    ys = [p[1] for p in pts]
    lo, hi, tv = nice_ticks(min(ys) - 3, max(ys) + 3, 3, (5, 10, 15, 20, 30, 60, 120))
    sgn = -1 if invert else 1
    a, b = (-hi, -lo) if invert else (lo, hi)
    svg = ""
    good = [p for p in pts if p[2]]
    if fit and len(good) > 1:
        xa, xb = good[0][0], good[-1][0]
        (x0, y0), (x1, y1) = (_xy(x, sgn * (fit[0] * x + fit[1]), n, a, b) for x in (xa, xb))
        svg += f'<path class="ln fit" d="M{x0:.2f} {y0:.2f}L{x1:.2f} {y1:.2f}"/>'
    svg += _dots([(x, sgn * v) for x, v, ok, _ in pts if not ok], n, a, b, "off")
    svg += _dots([(x, sgn * v) for x, v, ok, _ in good], n, a, b, "on")
    body = f'<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{svg}</svg>'
    for x, v, _ok, tip in pts:
        px, py = _xy(x, sgn * v, n, a, b)
        body += f'<i class="sp" style="left:{px:.2f}%;top:{py:.2f}%" data-tip="{escape(tip)}"></i>'
    return _frame(body, [(pct(sgn * v, a, b), fmt(v)) for v in tv],
                  [(i / max(n - 1, 1) * 100, t) for i, t in xlabels], label, height)


# --------------------------------------------------------------------------
# the season in one picture
# --------------------------------------------------------------------------
@dataclass
class SeasonWeek:
    start: date
    plan: float | None
    done: float | None          # None for weeks still to come
    tip: str
    now: bool = False


def _fit(name: str, width: float, short: dict[str, str]) -> str:
    """Longest of name / configured short form / initial that fits `width` px."""
    for cand in (name, short.get(name.lower(), name[:4]), name[:1]):
        if len(cand) * 6.8 + 8 <= width:
            return cand
    return ""


# The labels are chosen for these two plot widths (phone, everything wider); the
# stylesheet shows one set or the other.
NARROW, WIDE = 330, 700


def season_ribbon(weeks: Sequence[SeasonWeek], phases: Sequence[tuple[str, int, int, str, bool]],
                  races: Sequence[tuple[date, str, bool, bool, str]], short: dict[str, str]) -> str:
    """Every week of the season as one column: the plan behind, the running done in
    front. Phases run along the bottom, races stand on top as flags.

    phases: (name, first week, last week, tooltip, recovery);
    races: (date, short name, priority A, the next one, tooltip)."""
    n, first = len(weeks), weeks[0].start
    top = max([w.plan or 0 for w in weeks] + [w.done or 0 for w in weeks] + [1]) * 1.04
    cols = "".join(
        f'<div class="wk{" now" if w.now else ""}{"" if w.done is None else " past"}" data-tip="{escape(w.tip)}">'
        + (f'<i class="pl" style="height:{pct(w.plan, 0, top):.1f}%"></i>' if w.plan else "")
        + (f'<i class="dn" style="height:{pct(w.done, 0, top):.1f}%"></i>' if w.done else "") + '</div>'
        for w in weeks)

    seg = ""
    for name, i0, i1, tip, rec in phases:
        share = (i1 - i0 + 1) / n
        seg += (f'<span class="ph{" rec" if rec else ""}" style="left:{i0 / n * 100:.2f}%;width:{share * 100:.2f}%" '
                f'data-tip="{escape(tip)}"><b class="wide">{escape(_fit(name, share * WIDE, short))}</b>'
                f'<b class="narrow">{escape(_fit(name, share * NARROW, short))}</b></span>')

    at = lambda d: min(max(((d - first).days + 0.5) / (7 * n) * 100, 0), 100)
    named: dict[int, set[int]] = {NARROW: set(), WIDE: set()}
    for width, chosen in named.items():          # A races and the next one get their name first
        taken: list[tuple[float, float]] = []
        for i in sorted(range(len(races)), key=lambda i: (not races[i][2], not races[i][3])):
            half = (len(races[i][1]) * 7 + 10) / 2
            x = min(max(at(races[i][0]) / 100 * width, half), width - half)
            if all(x + half < a or x - half > b for a, b in taken):
                taken.append((x - half, x + half))
                chosen.add(i)
    flags = ""
    for i, (d, name, is_a, is_next, tip) in enumerate(races):
        cls = "".join(c for c, on in ((" a", is_a), (" next", is_next), (" nn", i not in named[NARROW]),
                                      (" nw", i not in named[WIDE])) if on)
        x = at(d)
        edge = " l" if x < 6 else " r" if x > 94 else ""
        flags += f'<span class="flag{cls}{edge}" style="left:{x:.2f}%" data-tip="{escape(tip)}"><b>{escape(name)}</b></span>'

    months, seen = "", first.month
    for i, w in enumerate(weeks):
        if w.start.month != seen and i:
            seen = w.start.month
            if i / n * NARROW > NARROW - 26:         # no room for the name before the edge
                continue
            months += f'<span style="left:{i / n * 100:.2f}%">{w.start:%b}</span>'
    done = sum(w.done or 0 for w in weeks)
    label = f"Running km per week across the season, plan and done. {done:.0f} km so far."
    return (f'<div class="ribbon" role="img" aria-label="{escape(label)}"><div class="flags">{flags}</div>'
            f'<div class="wks">{cols}</div><div class="phs">{seg}</div><div class="mos">{months}</div></div>')
