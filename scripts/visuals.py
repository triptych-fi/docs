#!/usr/bin/env python3
"""Draws the docs' animated diagrams (images/*.svg) and prints the example tables, from the same position math the
pages describe. Run from the repo root: python3 scripts/visuals.py

Every number in the diagrams and in the examples on the pages comes from here. The risk settings (SIGMA_*, PENALTY) are
the live ones for ETH and USDG, read from the risk config on 2026-12-06. They can only be lowered.
"""
import math, os, json

OUT = os.path.join(os.path.dirname(__file__), "..", "images")

# The running example: an ETH / USDG position
P0, PA, PB = 3000.0, 2700.0, 3300.0
MARGIN, LEVERAGE = 1000.0, 3.0
SIZE = MARGIN * LEVERAGE
DEBT = SIZE - MARGIN
EXAMPLE_DAYS, EXAMPLE_SWAP_FEES = 30, 100.0  # Assumed swap fees earned, in USDG
SIGMA_ETH, SIGMA_USD, PENALTY = 1.04, 1.02, 1.08

BG, PANEL, GRID = "#121714", "#1c221f", "#222a26"
TEXT, MUTED, FAINT = "#dee3e0", "#84908a", "#626a66"
GREEN, RED, AMBER, BLUE = "#72e4bd", "#e8757a", "#e3c477", "#8fa8f0"
DUR = 12


def amounts(L, p, pa=PA, pb=PB):
    """Tokens held by liquidity L in [pa, pb] at price p: (ETH, USDG)"""
    s, sa, sb = math.sqrt(min(max(p, pa), pb)), math.sqrt(pa), math.sqrt(pb)
    return L * (1 / s - 1 / sb), L * (s - sa)


def value(L, p):
    x, y = amounts(L, p)
    return x * p + y


L = SIZE / value(1.0, P0)
X0, Y0 = amounts(L, P0)

# The position types: how the 2,000 of debt is split. dx in ETH, dy in USDG
def split(dx):
    return dx, DEBT - dx * P0

TYPES = {
    "long": ("Long ETH", "borrows USDG only", split(0)),
    "balanced": ("Balanced", "borrows both, at the range's ratio", split(X0 * DEBT / SIZE)),
    "hedged": ("Hedged", "a custom split, between balanced and neutral", split(X0 * (DEBT / SIZE + 1) / 2)),
    "neutral": ("Neutral", "borrows the ETH the position holds", split(X0)),
    "short": ("Short ETH", "borrows ETH only", split(DEBT / P0)),
}


def equity(p, dx, dy):
    return value(L, p) - dx * p - dy


def exposure(p, dx, dy):
    """ETH exposure as a multiple of margin: net ETH held, valued, over equity"""
    x, _ = amounts(L, p)
    return (x - dx) * p / equity(p, dx, dy)


def corners(p, dx, dy):
    """(label, collateral, debt) in each of the four stress cases, USDG at 1"""
    out = []
    for se, le in ((1 / SIGMA_ETH, "ETH down"), (SIGMA_ETH, "ETH up")):
        for su, lu in ((1 / SIGMA_USD, "USDG down"), (SIGMA_USD, "USDG up")):
            pe, pu = p * se, su
            x, y = amounts(L, pe / pu)
            out.append((f"{le}, {lu}", x * pe + y * pu, dx * pe + dy * pu))
    return out


def health(p, dx, dy):
    return min(c / (d * PENALTY) for _, c, d in corners(p, dx, dy) if d > 0)


def liq_prices(dx, dy):
    """The prices below and above P0 where health reaches 1 (None if it never does within 5x)"""
    def solve(lo, hi):
        if (health(lo, dx, dy) - 1) * (health(hi, dx, dy) - 1) > 0:
            return None
        for _ in range(80):
            mid = (lo + hi) / 2
            if (health(lo, dx, dy) - 1) * (health(mid, dx, dy) - 1) <= 0:
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2
    return solve(P0 / 5, P0), solve(P0, P0 * 5)


def max_leverage(width, mode):
    """The highest leverage that passes the health check, for a range of P0/(1+width) .. P0*(1+width), opening fee 0.
    mode: "long" (debt in USDG), "short" (debt in ETH), "balanced" (debt in the range's ratio). Capped at 100x like
    the contracts' preview"""
    pa, pb = (P0 / (1 + width), P0 * (1 + width)) if width else (P0 * 1e-9, P0 * 1e9)
    unit = amounts(1.0, P0, pa, pb)
    liq = 1.0 / (unit[0] * P0 + unit[1])  # liquidity worth 1 at P0
    share = unit[0] * P0 * liq
    eth = {"long": 0.0, "short": 1.0, "balanced": share}[mode]

    def ok(lev):
        debt = lev - 1
        dx, dy = debt * eth / P0, debt * (1 - eth)
        for se in (1 / SIGMA_ETH, SIGMA_ETH):
            for su in (1 / SIGMA_USD, SIGMA_USD):
                pe, pu = P0 * se, su
                x, y = amounts(liq * lev, pe / pu, pa, pb)
                if x * pe + y * pu < (dx * pe + dy * pu) * PENALTY:
                    return False
        return True

    lo, hi = 1.0, 100.0
    if ok(hi):
        return hi
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
    return lo


WIDTHS = [0.01, 0.05, 0.10, 0.25, 0.50, 1.00, 0]


def max_leverage_diagram():
    W, H, x0, x1, y0, y1 = 720, 348, 64, 692, 78, 290
    wmin, wmax, lmax = 0.01, 2.0, 14.0
    X = lambda w: x0 + (math.log(w) - math.log(wmin)) / (math.log(wmax) - math.log(wmin)) * (x1 - x0)
    Y = lambda l: y1 - (min(l, lmax) - 1) / (lmax - 1) * (y1 - y0)
    ws = [wmin * (wmax / wmin) ** (i / 100) for i in range(101)]
    s = head(W, H, "Maximum leverage against the width of the range")
    s += f'<text x="28" y="34" class="t">Maximum leverage</text><text x="28" y="54" class="s">ETH / USDG, by range width and by what is borrowed</text>'
    for l in (2, 4, 6, 8, 10, 12, 14):
        s += f'<line x1="{x0}" x2="{x1}" y1="{n(Y(l),1)}" y2="{n(Y(l),1)}" stroke="{GRID}" stroke-dasharray="2 5"/><text x="{x0-8}" y="{n(Y(l)+4,1)}" text-anchor="end" class="l">{l}x</text>'
    for w in (0.01, 0.05, 0.10, 0.25, 0.50, 1.00, 2.00):
        s += f'<text x="{n(X(w),1)}" y="{y1+18}" text-anchor="middle" class="l">±{n(w*100,0)}%</text>'
    s += f'<text x="{x1}" y="{y1+36}" text-anchor="end" class="f">RANGE WIDTH</text>'
    # long and short allow the same: one line for both
    cols = {"balanced": TEXT, "long": GREEN}
    names = {"balanced": "Balanced: borrow both", "long": "Long or Short: borrow one token"}
    for mode, col in cols.items():
        path = "M" + " L".join(f"{n(X(w),1)} {n(Y(max_leverage(w, mode)),1)}" for w in ws)
        s += f'<path d="{path}" fill="none" stroke="{col}" stroke-width="2.3" stroke-linejoin="round"/>'
    lx = x0
    for mode, col in cols.items():
        s += f'<text x="{lx}" y="{y1+36}" class="l"><tspan fill="{col}">■</tspan> {names[mode]}</text>'
        lx += 40 + 6.2 * len(names[mode])
    # a cursor sweeps the widths and back; the readout shows the nearest of the table's widths
    N = 120
    stops = [0.01, 0.05, 0.10, 0.25, 0.50, 1.00]
    sweep = [wmin * (1.4 / wmin) ** ((1 - math.cos(2 * math.pi * i / N)) / 2) for i in range(N + 1)]
    near = [min(stops, key=lambda v: abs(math.log(v) - math.log(w))) for w in sweep]
    cx = [n(X(w), 1) for w in sweep]
    s += f'<line y1="{y0}" y2="{y1}" stroke="{TEXT}" stroke-opacity="0.25">{anim("x1", cx)}{anim("x2", cx)}</line>'
    for mode, col in cols.items():
        cy = [n(Y(max_leverage(w, mode)), 1) for w in sweep]
        s += f'<circle r="4.5" fill="{col}">{anim("cx", cx)}{anim("cy", cy)}</circle>'
    s += readout([f"Range ±{n(v*100,0)}%" for v in near], f'x="{W-28}" y="30" text-anchor="end" class="s"')
    s += readout([f"{n(max_leverage(v, 'balanced'),1)}x" for v in near], f'x="{W-28}" y="50" text-anchor="end" class="t"')
    s += readout([f"{n(max_leverage(v, 'long'),1)}x" for v in near], f'x="{W-28}" y="68" text-anchor="end" class="t" style="fill:{GREEN}"')
    write("max-leverage.svg", s)


# ---------------------------------------------------------------- drawing

def n(v, d=1):
    return f"{v:.{d}f}".rstrip("0").rstrip(".") if d else f"{v:.0f}"


def money(v):
    return f"{v:,.0f}"


def head(w, h, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{title}">'
        "<style>text{font-family:Geist,Inter,system-ui,-apple-system,'Segoe UI',sans-serif}"
        f".t{{fill:{TEXT};font-size:15px;font-weight:600}}.s{{fill:{MUTED};font-size:12px}}"
        f".l{{fill:{MUTED};font-size:11px}}.f{{fill:{FAINT};font-size:10px}}.b{{font-size:11px;font-weight:600}}</style>"
        f'<rect width="{w}" height="{h}" rx="14" fill="{BG}"/>'
    )


def kt(vals):
    return ";".join(n(v, 4) for v in vals)


def anim(attr, values, key_times=None, discrete=False, dur=DUR):
    k = f' keyTimes="{kt(key_times)}"' if key_times else ""
    c = ' calcMode="discrete"' if discrete else ""
    return f'<animate attributeName="{attr}" values="{";".join(str(v) for v in values)}"{k}{c} dur="{dur}s" repeatCount="indefinite"/>'


def when(flags):
    """An opacity animation that shows its element in the frames where flags is true (frames evenly spaced)"""
    vals, times = [1 if flags[0] else 0], [0]
    for i, f in enumerate(flags[1:], 1):
        if (1 if f else 0) != vals[-1]:
            vals.append(1 if f else 0); times.append(i / (len(flags) - 1))
    if times[-1] < 1:
        vals.append(vals[-1]); times.append(1)
    return anim("opacity", vals, times, discrete=True)


def readout(frames, attrs):
    """A text that changes: one string per frame, each shown while it is the current one"""
    out = ""
    for label in dict.fromkeys(frames):
        out += f'<text {attrs} opacity="0">{label}{when([f == label for f in frames])}</text>'
    return out


def pill(x1, label, col, flags):
    w = 34 + 6.6 * len(label)
    return (f'<g opacity="0">{when(flags)}<rect x="{n(x1-w,1)}" y="22" width="{n(w,1)}" height="24" rx="12" fill="{col}" fill-opacity="0.15"/>'
            f'<text x="{n(x1-w/2,1)}" y="38" text-anchor="middle" class="b" fill="{col}">{label}</text></g>')


def write(name, body):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w") as f:
        f.write(body + "</svg>\n")


# ---------------------------------------------------------------- payoff charts

def payoff(key):
    title, sub, (dx, dy) = TYPES[key]
    W, H, x0, x1, y0, y1 = 720, 400, 64, 692, 78, 330
    pmin, pmax = 2300.0, 3700.0
    all_pnl = [equity(p, *t[2]) - MARGIN for t in TYPES.values() for p in (pmin, pmax, P0, PA, PB)]
    pnl_min, pnl_max = min(all_pnl) - 60, max(all_pnl) + EXAMPLE_SWAP_FEES + 80
    X = lambda p: x0 + (p - pmin) / (pmax - pmin) * (x1 - x0)
    Y = lambda pnl: y1 - (pnl - pnl_min) / (pnl_max - pnl_min) * (y1 - y0)
    ps = [pmin + (pmax - pmin) * i / 140 for i in range(141)]
    price_only = "M" + " L".join(f"{n(X(p),1)} {n(Y(equity(p, dx, dy) - MARGIN),1)}" for p in ps)
    with_fees = "M" + " L".join(
        f"{n(X(p),1)} {n(Y(equity(p, dx, dy) - MARGIN + EXAMPLE_SWAP_FEES),1)}" for p in ps
    )
    s = head(W, H, f"{title}: profit or loss at each ETH price, with and without example swap fees")
    s += f'<text x="28" y="34" class="t">{title} · {n(LEVERAGE,0)}x</text><text x="28" y="54" class="s">{sub}</text>'
    lo, hi = liq_prices(dx, dy)
    s += f'<text x="{W-28}" y="34" text-anchor="end" class="s">ETH exposure at entry</text>'
    e0 = exposure(P0, dx, dy)
    tone = GREEN if e0 > 0.05 else RED if e0 < -0.05 else TEXT
    s += f'<text x="{W-28}" y="54" text-anchor="end" class="t" style="fill:{tone}">{"+" if e0 > 0.05 else ""}{n(e0,2)}x</text>'
    # range band, grid
    s += f'<rect x="{n(X(PA),1)}" y="{y0}" width="{n(X(PB)-X(PA),1)}" height="{y1-y0}" fill="{GREEN}" fill-opacity="0.06"/>'
    s += f'<text x="{n(X(PA)+6,1)}" y="{y0+14}" class="f">RANGE</text>'
    for pnl in range(-600, 201, 200):
        if pnl_min <= pnl <= pnl_max:
            s += f'<line x1="{x0}" x2="{x1}" y1="{n(Y(pnl),1)}" y2="{n(Y(pnl),1)}" stroke="{GRID}" stroke-dasharray="2 5"/>'
            s += f'<text x="{x0-8}" y="{n(Y(pnl)+4,1)}" text-anchor="end" class="l">{money(pnl)}</text>'
    s += f'<text x="{x0}" y="{y0-8}" class="f">PNL (USDG)</text>'
    for p in (2400, 2700, 3000, 3300, 3600):
        s += f'<text x="{n(X(p),1)}" y="{y1+18}" text-anchor="middle" class="l">{money(p)}</text>'
    s += f'<text x="{x1}" y="{y1+36}" text-anchor="end" class="f">ETH PRICE</text>'
    s += f'<line x1="{x0}" x2="{x1}" y1="{n(Y(0),1)}" y2="{n(Y(0),1)}" stroke="{MUTED}" stroke-opacity="0.6"/>'
    s += f'<text x="{x0}" y="{y1+36}" class="l"><tspan fill="{GREEN}">—</tspan><tspan fill="{RED}">—</tspan> {EXAMPLE_DAYS}-day example · +{money(EXAMPLE_SWAP_FEES)} USDG in swap fees</text>'
    s += f'<line x1="{x0}" x2="{x0+22}" y1="{y1+50}" y2="{y1+50}" stroke="{MUTED}" stroke-width="2" stroke-dasharray="5 4"/>'
    s += f'<text x="{x0+30}" y="{y1+54}" class="l">Price only</text>'
    for lp in (lo, hi):
        if lp and pmin < lp < pmax:
            s += f'<line x1="{n(X(lp),1)}" x2="{n(X(lp),1)}" y1="{y0}" y2="{y1}" stroke="{AMBER}" stroke-dasharray="4 4" stroke-opacity="0.8"/>'
            s += f'<text x="{n(X(lp),1)}" y="{y1-6}" text-anchor="middle" class="f" style="fill:{AMBER}">LIQ {money(lp)}</text>'
    # the curve after fees, green above break-even and red below
    m = n(Y(0), 1)
    s += f'<clipPath id="up"><rect x="0" y="0" width="{W}" height="{m}"/></clipPath><clipPath id="dn"><rect x="0" y="{m}" width="{W}" height="{H}"/></clipPath>'
    s += f'<path d="{price_only}" fill="none" stroke="{MUTED}" stroke-width="2" stroke-dasharray="5 4"/>'
    s += f'<path d="{with_fees}" fill="none" stroke="{GREEN}" stroke-width="2.5" stroke-linejoin="round" clip-path="url(#up)"/>'
    s += f'<path d="{with_fees}" fill="none" stroke="{RED}" stroke-width="2.5" stroke-linejoin="round" clip-path="url(#dn)"/>'
    s += f'<line x1="{n(X(P0),1)}" x2="{n(X(P0),1)}" y1="{y0}" y2="{y1}" stroke="{MUTED}" stroke-opacity="0.35"/>'
    s += f'<text x="{n(X(P0),1)}" y="{y0-6}" text-anchor="middle" class="f">ENTRY</text>'
    # the price, sweeping: entry, up, back, down, back
    N = 72
    sweep = [P0 + (pmax - 80 - P0) * math.sin(2 * math.pi * i / N) if i <= N / 2 else P0 + (P0 - pmin - 80) * math.sin(2 * math.pi * i / N) for i in range(N + 1)]
    cx = [n(X(p), 1) for p in sweep]
    cy = [n(Y(equity(p, dx, dy) - MARGIN + EXAMPLE_SWAP_FEES), 1) for p in sweep]
    s += f'<line y1="{y0}" y2="{y1}" stroke="{TEXT}" stroke-opacity="0.25">{anim("x1", cx)}{anim("x2", cx)}</line>'
    s += f'<circle r="9" fill="{TEXT}" fill-opacity="0.15">{anim("cx", cx)}{anim("cy", cy)}</circle>'
    s += f'<circle r="4.5" fill="{TEXT}">{anim("cx", cx)}{anim("cy", cy)}</circle>'
    write(f"payoff-{key}.svg", s)


# ---------------------------------------------------------------- range

def smooth(points, t):
    for (ta, va), (tb, vb) in zip(points, points[1:]):
        if ta <= t <= tb:
            u = (t - ta) / (tb - ta)
            return va + (vb - va) * (1 - math.cos(math.pi * u)) / 2
    return points[-1][1]


def range_diagram():
    W, H, x0, x1, y0, y1 = 720, 362, 64, 692, 70, 250
    pmin, pmax = 2450.0, 3550.0
    pts = [(0, 3000), (0.10, 3140), (0.20, 2900), (0.30, 3180), (0.36, 3300), (0.45, 3460), (0.56, 3420), (0.66, 3300),
           (0.72, 3040), (0.78, 2700), (0.86, 2560), (0.94, 2620), (1.0, 3000)]
    X = lambda t: x0 + t * (x1 - x0)
    Y = lambda p: y1 - (p - pmin) / (pmax - pmin) * (y1 - y0)
    N = 120
    ts = [i / N for i in range(N + 1)]
    ps = [smooth(pts, t) for t in ts]
    path = "M" + " L".join(f"{n(X(t),1)} {n(Y(p),1)}" for t, p in zip(ts, ps))
    s = head(W, H, "A price moving through a position's range, and what the position holds")
    s += f'<text x="28" y="34" class="t">A range of {money(PA)} to {money(PB)}</text><text x="28" y="54" class="s">Fees are earned only while the price is inside it</text>'
    s += f'<rect x="{x0}" y="{n(Y(PB),1)}" width="{x1-x0}" height="{n(Y(PA)-Y(PB),1)}" fill="{GREEN}" fill-opacity="0.07"/>'
    for p, lab in ((PB, f"Max {money(PB)}"), (PA, f"Min {money(PA)}")):
        s += f'<line x1="{x0}" x2="{x1}" y1="{n(Y(p),1)}" y2="{n(Y(p),1)}" stroke="{GREEN}" stroke-opacity="0.5" stroke-dasharray="4 4"/>'
        s += f'<text x="{x0-8}" y="{n(Y(p)+4,1)}" text-anchor="end" class="l">{money(p)}</text>'
    s += f'<path d="{path}" fill="none" stroke="{GRID}" stroke-width="2"/>'
    s += f'<clipPath id="rev"><rect x="0" y="0" height="{H}" width="0">{anim("width", [x0, x1])}</rect></clipPath>'
    s += f'<path d="{path}" fill="none" stroke="{TEXT}" stroke-width="2" clip-path="url(#rev)"/>'
    cx, cy = [n(X(t), 1) for t in ts], [n(Y(p), 1) for p in ps]
    s += f'<circle r="9" fill="{TEXT}" fill-opacity="0.15">{anim("cx", cx)}{anim("cy", cy)}</circle><circle r="4.5" fill="{TEXT}">{anim("cx", cx)}{anim("cy", cy)}</circle>'
    # what it holds
    by, bw = 292, x1 - x0
    share = []
    for p in ps:
        x, y = amounts(1.0, p)
        share.append(x * p / (x * p + y))
    s += f'<text x="{x0}" y="{by-10}" class="l">WHAT THE POSITION HOLDS</text>'
    s += f'<rect x="{x0}" y="{by}" width="{bw}" height="22" rx="5" fill="{GREEN}" fill-opacity="0.85"/>'
    s += f'<rect x="{x0}" y="{by}" height="22" rx="5" fill="{BLUE}">{anim("width", [n(max(sh * bw, 0.01), 1) for sh in share])}</rect>'
    s += f'<text x="{x0+8}" y="{by+15}" class="b" fill="{BG}">ETH</text><text x="{x1-8}" y="{by+15}" text-anchor="end" class="b" fill="{BG}">USDG</text>'
    s += pill(x1, "Earning fees", GREEN, [PA < p < PB for p in ps])
    s += pill(x1, "Not earning", RED, [not PA < p < PB for p in ps])
    where = ["Above the range: all USDG" if p >= PB else "Below the range: all ETH" if p <= PA else "In range: holds both tokens" for p in ps]
    s += readout(where, f'x="{n((x0+x1)/2,1)}" y="{by+46}" text-anchor="middle" class="s"')
    write("range.svg", s)


# ---------------------------------------------------------------- leverage

# ---------------------------------------------------------------- stress test

def stress_diagram():
    W, H = 720, 336
    _, _, (dx, dy) = TYPES["long"]
    cs = corners(P0, dx, dy)
    hs = [c / (d * PENALTY) for _, c, d in cs]
    worst = hs.index(min(hs))
    s = head(W, H, "The four stress cases of the health check")
    s += f'<text x="28" y="34" class="t">The stress test</text><text x="28" y="54" class="s">The long {n(LEVERAGE,0)}x example, with ETH moved {n((SIGMA_ETH-1)*100,0)}% and USDG {n((SIGMA_USD-1)*100,0)}%</text>'
    bx, by, bs = 60, 100, 190
    s += f'<rect x="{bx}" y="{by}" width="{bs}" height="{bs}" rx="4" fill="{PANEL}" stroke="{GRID}"/>'
    s += f'<circle cx="{bx+bs/2}" cy="{by+bs/2}" r="4" fill="{TEXT}"/><text x="{bx+bs/2}" y="{by+bs/2-10}" text-anchor="middle" class="l">now</text>'
    s += f'<text x="{bx+bs/2}" y="{by+bs+20}" text-anchor="middle" class="f">ETH PRICE →</text>'
    s += f'<text transform="translate({bx-12} {by+bs/2}) rotate(-90)" text-anchor="middle" class="f">USDG PRICE →</text>'
    # corner order matches corners(): (ETH down, USDG down), (down, up), (up, down), (up, up)
    pos = [(bx, by + bs), (bx, by), (bx + bs, by + bs), (bx + bs, by)]
    slot, a, b = 0.14, 0.06, 0.62
    times = [0] + [a + i * slot for i in range(4)] + [b, 1]
    hops, hop_t = [], []
    for i, (px, py) in enumerate(pos):
        s += f'<line x1="{bx+bs/2}" y1="{by+bs/2}" x2="{px}" y2="{py}" stroke="{GRID}" stroke-dasharray="3 4"/><circle cx="{px}" cy="{py}" r="5" fill="{FAINT}"/>'
    order = [(bx + bs / 2, by + bs / 2)] + pos + [pos[worst], pos[worst]]
    # rest, then move in the last fifth of each slot
    for i, (pt, t) in enumerate(zip(order, times)):
        if i:
            hops.append(order[i - 1]); hop_t.append(times[i - 1] + (t - times[i - 1]) * 0.8)
        hops.append(pt); hop_t.append(t)
    order, times = hops, hop_t
    s += f'<circle r="11" fill="{AMBER}" fill-opacity="0.25">{anim("cx", [n(p[0],1) for p in order], times)}{anim("cy", [n(p[1],1) for p in order], times)}</circle>'
    s += f'<circle r="5.5" fill="{AMBER}">{anim("cx", [n(p[0],1) for p in order], times)}{anim("cy", [n(p[1],1) for p in order], times)}</circle>'
    # the four rows
    rx, ry, rw, rh = 320, 92, 250, 50
    top = max(max(c, d * PENALTY) for _, c, d in cs)
    for i, (label, c, d) in enumerate(cs):
        y = ry + i * rh
        t0, t1 = a + i * slot, a + (i + 1) * slot
        s += f'<g opacity="0.3">{anim("opacity", [0.3, 0.3, 1, 1], [0, t0, min(t0 + 0.03, 1), 1])}'
        s += f'<text x="{rx}" y="{y+2}" class="l">{label.upper()}</text>'
        s += f'<rect x="{rx}" y="{y+8}" width="{n(c/top*rw,1)}" height="9" rx="2" fill="{GREEN}"/><rect x="{rx}" y="{y+20}" width="{n(d*PENALTY/top*rw,1)}" height="9" rx="2" fill="{RED}"/>'
        s += f'<text x="{rx+rw+18}" y="{y+24}" class="t" style="fill:{AMBER if i == worst else TEXT}">{n(hs[i],2)}</text></g>'
    s += f'<text x="{rx}" y="{ry+4*rh+14}" class="l"><tspan fill="{GREEN}">■</tspan> collateral   <tspan fill="{RED}">■</tspan> debt × penalty</text>'
    wy = ry + worst * rh
    s += f'<g opacity="0">{anim("opacity", [0, 0, 1, 1], [0, b, b + 0.03, 1])}<rect x="{rx-10}" y="{wy-12}" width="{rw+80}" height="{rh-4}" rx="6" fill="none" stroke="{AMBER}"/><text x="{rx+rw+70}" y="{wy+24}" text-anchor="end" class="b" fill="{AMBER}"></text></g>'
    s += f'<text x="{W-28}" y="34" text-anchor="end" class="s">Health: the lowest of the four</text><text x="{W-28}" y="56" text-anchor="end" class="t" opacity="0" style="fill:{AMBER};font-size:18px">{n(min(hs),2)}{anim("opacity", [0, 0, 1, 1], [0, b, b + 0.03, 1])}</text>'
    write("stress-test.svg", s)
    return cs, hs


# ---------------------------------------------------------------- liquidation

def liquidation_diagram():
    W, H, x0, x1, y0, y1 = 720, 352, 64, 692, 74, 262
    _, _, (dx, dy) = TYPES["long"]
    lo, _ = liq_prices(dx, dy)
    pmin, pmax = lo - 190, P0 + 140
    end = lo - 110
    pts = [(0, P0), (0.08, P0 + 60), (0.18, P0 - 30), (0.28, P0 + 40), (0.38, P0 - 90), (0.48, P0 - 40), (0.58, P0 - 190),
           (0.66, P0 - 150), (0.76, lo + 60), (0.82, lo + 5), (0.90, end), (1.0, end)]
    X = lambda t: x0 + t * (x1 - x0)
    Y = lambda p: y1 - (p - pmin) / (pmax - pmin) * (y1 - y0)
    N = 120
    ts = [i / N for i in range(N + 1)]
    ps = [smooth(pts, t) for t in ts]
    hit = next(t for t, p in zip(ts, ps) if p <= lo)
    path = "M" + " L".join(f"{n(X(t),1)} {n(Y(p),1)}" for t, p in zip(ts, ps))
    s = head(W, H, "A falling price takes a leveraged position's health below 1.00")
    s += f'<text x="28" y="34" class="t">Toward liquidation</text><text x="28" y="54" class="s">The long {n(LEVERAGE,0)}x example as ETH falls</text>'
    for p, lab, col in ((P0, f"Entry {money(P0)}", MUTED), (lo, f"Liquidation price {money(lo)}", AMBER)):
        s += f'<line x1="{x0}" x2="{x1}" y1="{n(Y(p),1)}" y2="{n(Y(p),1)}" stroke="{col}" stroke-opacity="0.7" stroke-dasharray="4 4"/>'
        s += f'<text x="{x1}" y="{n(Y(p)-6,1)}" text-anchor="end" class="l" style="fill:{col}">{lab}</text>'
    s += f'<clipPath id="rev"><rect x="0" y="0" height="{H}" width="0">{anim("width", [x0, x1])}</rect></clipPath>'
    cut = n(X(hit), 1)
    s += f'<clipPath id="ok"><rect x="0" y="0" width="{cut}" height="{H}"/></clipPath><clipPath id="bad"><rect x="{cut}" y="0" width="{W}" height="{H}"/></clipPath>'
    s += f'<g clip-path="url(#rev)"><path d="{path}" fill="none" stroke="{GREEN}" stroke-width="2.2" clip-path="url(#ok)"/><path d="{path}" fill="none" stroke="{RED}" stroke-width="2.2" clip-path="url(#bad)"/></g>'
    cx, cy = [n(X(t), 1) for t in ts], [n(Y(p), 1) for p in ps]
    s += f'<circle r="4.5" fill="{TEXT}">{anim("cx", cx)}{anim("cy", cy)}</circle>'
    # health gauge
    gy, gw = 302, x1 - x0
    hmax = 1.5
    hv = [health(p, dx, dy) for p in ps]
    one = x0 + gw * (1.0 / hmax)
    s += f'<text x="{x0}" y="{gy-10}" class="l">HEALTH</text><rect x="{x0}" y="{gy}" width="{gw}" height="14" rx="4" fill="{PANEL}"/>'
    s += f'<rect x="{x0}" y="{gy}" height="14" rx="4" fill="{GREEN}">{anim("width", [n(max(min(h, hmax) / hmax * gw, 0.01), 1) for h in hv])}{anim("fill", [GREEN if h >= 1 else RED for h in hv], discrete=True)}</rect>'
    s += f'<line x1="{n(one,1)}" x2="{n(one,1)}" y1="{gy-5}" y2="{gy+19}" stroke="{TEXT}"/><text x="{n(one,1)}" y="{gy+32}" text-anchor="middle" class="l">1.00</text>'
    s += pill(x1, "Healthy", GREEN, [h >= 1 for h in hv])
    s += pill(x1, "Can be liquidated", RED, [h < 1 for h in hv])
    s += readout([f"{h:.2f}" for h in hv], f'x="{x1}" y="{gy-10}" text-anchor="end" class="t"')
    write("liquidation.svg", s)
    return lo


# ---------------------------------------------------------------- interest rate

def rate_diagram():
    W, H, x0, x1, y0, y1 = 720, 344, 64, 692, 78, 290
    rmax = 0.36
    X = lambda u: x0 + u * (x1 - x0)
    Y = lambda r: y1 - r / rmax * (y1 - y0)
    def rate(u, rt):
        return rt * (1 + 0.75 * (u - 0.9) / 0.9) if u < 0.9 else rt * (1 + 3 * (u - 0.9) / 0.1)
    def curve(rt):
        return f"M{n(X(0),1)} {n(Y(rate(0, rt)),1)} L{n(X(0.9),1)} {n(Y(rt),1)} L{n(X(1),1)} {n(Y(rate(1, rt)),1)}"
    r_a, r_b = 0.04, 0.08
    a, b = 0.30, 0.68
    N = 120
    us, rts = [], []
    for i in range(N + 1):
        t = i / N
        if t <= a:
            u, rt = 0.60 + (0.97 - 0.60) * (1 - math.cos(math.pi * t / a)) / 2, r_a
        elif t <= b:
            u, rt = 0.97, r_a * (r_b / r_a) ** ((t - a) / (b - a))
        else:
            u, rt = 0.97 - (0.97 - 0.88) * (1 - math.cos(math.pi * (t - b) / (1 - b))) / 2, r_b
        us.append(u); rts.append(rt)
    s = head(W, H, "The interest rate curve, and how it lifts while utilization stays high")
    s += f'<text x="28" y="34" class="t">One curve, which moves</text><text x="28" y="54" class="s">Borrow rate against utilization</text>'
    for r in (0.1, 0.2, 0.3):
        s += f'<line x1="{x0}" x2="{x1}" y1="{n(Y(r),1)}" y2="{n(Y(r),1)}" stroke="{GRID}" stroke-dasharray="2 5"/><text x="{x0-8}" y="{n(Y(r)+4,1)}" text-anchor="end" class="l">{n(r*100,0)}%</text>'
    for u in (0, 0.25, 0.5, 0.75, 1):
        s += f'<text x="{n(X(u),1)}" y="{y1+18}" text-anchor="middle" class="l">{n(u*100,0)}%</text>'
    s += f'<text x="{x1}" y="{y1+36}" text-anchor="end" class="f">UTILIZATION</text>'
    s += f'<line x1="{n(X(0.9),1)}" x2="{n(X(0.9),1)}" y1="{y0}" y2="{y1}" stroke="{AMBER}" stroke-opacity="0.7" stroke-dasharray="4 4"/><text x="{n(X(0.9)-6,1)}" y="{y0+12}" text-anchor="end" class="l" style="fill:{AMBER}">Target 90%</text>'
    s += f'<path d="{curve(r_a)}" fill="none" stroke="{FAINT}" stroke-width="1.5" stroke-dasharray="3 4"/>'
    s += f'<path fill="none" stroke="{GREEN}" stroke-width="2.5" stroke-linejoin="round">{anim("d", [curve(rt) for rt in rts])}</path>'
    cx, cy = [n(X(u), 1) for u in us], [n(Y(rate(u, rt)), 1) for u, rt in zip(us, rts)]
    s += f'<circle r="9" fill="{TEXT}" fill-opacity="0.15">{anim("cx", cx)}{anim("cy", cy)}</circle><circle r="4.5" fill="{TEXT}">{anim("cx", cx)}{anim("cy", cy)}</circle>'
    s += f'<circle r="3.5" fill="{GREEN}" cx="{n(X(0.9),1)}">{anim("cy", [n(Y(rt),1) for rt in rts])}</circle>'
    s += f'<text x="{n(X(0.9)-10,1)}" class="l" text-anchor="end" style="fill:{GREEN}">rate at target{anim("y", [n(Y(rt)-8,1) for rt in rts])}</text>'
    s += f'<text x="{W-28}" y="34" text-anchor="end" class="s">Rate at target</text>'
    s += readout([f"{rt*100:.1f}%" for rt in rts], f'x="{W-28}" y="54" text-anchor="end" class="t" style="fill:{GREEN}"')
    s += f'<text x="{x0}" y="{y1+36}" class="l"><tspan fill="{FAINT}">┄</tspan> where the curve started</text>'
    write("rate-curve.svg", s)


# ---------------------------------------------------------------- stock gap

def stock_diagram():
    W, H, x0, x1, y0, y1 = 720, 340, 64, 692, 78, 280
    X = lambda t: x0 + t * (x1 - x0)
    lo_v, hi_v = 86.0, 104.0
    Y = lambda v: y1 - (v - lo_v) / (hi_v - lo_v) * (y1 - y0)
    a, b = 0.30, 0.74
    N = 150
    ts = [i / N for i in range(N + 1)]
    def pool(t):
        base = [(0, 100), (0.1, 101), (0.2, 99.6), (a, 100.4), (0.42, 98.6), (0.55, 95.5), (0.65, 93.2), (b, 91.6), (0.84, 92.4), (0.93, 91.2), (1, 92)]
        return smooth(base, t) + 0.35 * math.sin(55 * t)
    close = pool(a)
    def oracle(t):
        return pool(t) + 0.12 * math.sin(40 * t) if t < a or t >= b else close
    pp = "M" + " L".join(f"{n(X(t),1)} {n(Y(pool(t)),1)}" for t in ts)
    op = "M" + " L".join(f"{n(X(t),1)} {n(Y(oracle(t)),1)}" for t in ts)
    s = head(W, H, "A stock token over a weekend: the oracle price freezes, then jumps at the open")
    s += f'<text x="28" y="34" class="t">Over a market close</text><text x="28" y="54" class="s">A stock token\'s oracle price and pool price</text>'
    s += f'<rect x="{n(X(a),1)}" y="{y0}" width="{n(X(b)-X(a),1)}" height="{y1-y0}" fill="{TEXT}" fill-opacity="0.04"/><text x="{n((X(a)+X(b))/2,1)}" y="{y0+16}" text-anchor="middle" class="f">MARKET CLOSED</text>'
    for t, lab in ((a, "Close"), (b, "Open")):
        s += f'<line x1="{n(X(t),1)}" x2="{n(X(t),1)}" y1="{y0}" y2="{y1}" stroke="{GRID}"/><text x="{n(X(t),1)}" y="{y1+18}" text-anchor="middle" class="l">{lab}</text>'
    s += f'<clipPath id="rev"><rect x="0" y="0" height="{H}" width="0">{anim("width", [x0, x1])}</rect></clipPath>'
    s += f'<g clip-path="url(#rev)"><path d="{pp}" fill="none" stroke="{BLUE}" stroke-width="2"/><path d="{op}" fill="none" stroke="{AMBER}" stroke-width="2.4" stroke-linejoin="round"/></g>'
    s += f'<text x="{x0}" y="{y1+40}" class="l"><tspan fill="{AMBER}">■</tspan> oracle price: health and liquidations   <tspan fill="{BLUE}">■</tspan> pool price: value and PnL</text>'
    gx = X(b)
    s += f'<g opacity="0">{anim("opacity", [0, 0, 1, 1], [0, b, b + 0.02, 1])}<line x1="{n(gx+10,1)}" x2="{n(gx+10,1)}" y1="{n(Y(close),1)}" y2="{n(Y(pool(b)),1)}" stroke="{RED}" stroke-width="1.5"/><text x="{n(gx+18,1)}" y="{n((Y(close)+Y(pool(b)))/2+4,1)}" class="b" fill="{RED}">the gap</text></g>'
    s += pill(x1, "Market open", GREEN, [t < a or t >= b for t in ts])
    s += pill(x1, "Market closed", MUTED, [a <= t < b for t in ts])
    write("stock-gap.svg", s)


# ---------------------------------------------------------------- contract diagrams

def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def box(x, y, w, h, title, sub="", col=None, extra=""):
    out = f'<g>{extra}<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{PANEL}" stroke="{col or GRID}"/>'
    ty = y + h / 2 + (4 if not sub else -3)
    out += f'<text x="{x+w/2}" y="{n(ty,1)}" text-anchor="middle" class="b" fill="{col or TEXT}">{esc(title)}</text>'
    if sub:
        out += f'<text x="{x+w/2}" y="{n(ty+15,1)}" text-anchor="middle" class="l">{esc(sub)}</text>'
    return out + "</g>"


def chip(x, y, w, label, col=MUTED):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="14" fill="none" stroke="{col}" stroke-opacity="0.6"/>'
            f'<text x="{x+w/2}" y="{y+18}" text-anchor="middle" class="b" fill="{col}">{esc(label)}</text>')


def head_of(a, b, col):
    """An arrowhead at b, pointing away from a"""
    d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    l, w = 7, 3.6
    p1 = (b[0] - ux * l - uy * w, b[1] - uy * l + ux * w)
    p2 = (b[0] - ux * l + uy * w, b[1] - uy * l - ux * w)
    return f'<path d="M{n(b[0],1)} {n(b[1],1)} L{n(p1[0],1)} {n(p1[1],1)} L{n(p2[0],1)} {n(p2[1],1)} Z" fill="{col}"/>'


def wire(pts, both=False, col=None, dashed=False, flow=True):
    """A connection through pts, with an arrowhead and dashes that travel along it"""
    d = "M" + " L".join(f"{n(x,1)} {n(y,1)}" for x, y in pts)
    base = FAINT if flow or not col else col
    out = f'<path d="{d}" fill="none" stroke="{base}" stroke-opacity="{1 if flow or not col else 0.7}" stroke-width="1.3" stroke-linejoin="round"{" stroke-dasharray=\"3 4\"" if dashed else ""}/>'
    if flow:
        out += f'<path d="{d}" fill="none" stroke="{col or GREEN}" stroke-width="1.6" stroke-linejoin="round" stroke-dasharray="3 15" stroke-linecap="round">{anim("stroke-dashoffset", [36, 0], dur=2.4)}</path>'
    out += head_of(pts[-2], pts[-1], col or MUTED)
    if both:
        out += head_of(pts[1], pts[0], col or MUTED)
    return out


def frame(x, y, w, h, label, col=GREEN, right=False):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{col}" fill-opacity="0.04" stroke="{col}" stroke-opacity="0.35" stroke-dasharray="5 5"/>'
            f'<text x="{x+w-14 if right else x+14}" y="{y+20}" text-anchor="{"end" if right else "start"}" class="f" style="fill:{col}">{esc(label.upper())}</text>')


def hero_diagram():
    W, H = 960, 440
    # Exact vector paths from logo/dark.svg (viewBox 8 12 278 76)
    wordmark = (
        "M112.987 64.0V36.5H104.484V31.22H127.364V36.5H118.982V64.0Z"
        "M130.07 64.0V40.086H135.515V45.377L135.075 44.607Q135.878 41.912 137.671 40.8615Q139.464 39.811 141.95 39.811H143.38V44.926H141.312Q138.859 44.926 137.352 46.4275Q135.845 47.929 135.845 50.668V64.0Z"
        "M146.086 64.0V40.086H151.861V64.0ZM146.086 37.38V31.22H151.861V37.38Z"
        "M156.734 72.8V40.086H162.179V44.838L161.618 43.617Q162.861 41.703 164.984 40.6305Q167.107 39.558 169.846 39.558Q173.256 39.558 175.99 41.2135Q178.723 42.869 180.324 45.6905Q181.924 48.512 181.924 52.043Q181.924 55.53 180.34 58.3735Q178.756 61.217 176.023 62.8725Q173.289 64.528 169.813 64.528Q167.206 64.528 165.028 63.505Q162.85 62.482 161.585 60.524L162.509 59.38V72.8Z"
        "M169.175 59.248Q171.155 59.248 172.679 58.324Q174.202 57.4 175.066 55.7665Q175.929 54.133 175.929 52.043Q175.929 49.942 175.066 48.3305Q174.202 46.719 172.679 45.7785Q171.155 44.838 169.175 44.838Q167.261 44.838 165.743 45.762Q164.225 46.686 163.367 48.3195Q162.509 49.953 162.509 52.043Q162.509 54.133 163.367 55.7665Q164.225 57.4 165.743 58.324Q167.261 59.248 169.175 59.248Z"
        "M196.796 64.264Q192.737 64.264 190.51 62.0365Q188.282 59.809 188.282 55.783V45.201H184.157V40.086H184.597Q186.357 40.086 187.32 39.1455Q188.282 38.205 188.282 36.445V34.63H194.057V40.086H199.579V45.201H194.057V55.453Q194.057 56.674 194.475 57.51Q194.893 58.346 195.801 58.775Q196.708 59.204 198.094 59.204Q198.413 59.204 198.831 59.16Q199.249 59.116 199.667 59.072V64.0Q199.04 64.099 198.248 64.1815Q197.456 64.264 196.796 64.264Z"
        "M206.52 73.68Q205.552 73.68 204.628 73.5205Q203.704 73.361 202.967 72.998V68.169Q203.539 68.312 204.337 68.4385Q205.134 68.565 205.838 68.565Q207.829 68.565 208.742 67.663Q209.655 66.761 210.326 65.265L211.921 61.58L211.833 66.431L201.416 40.086H207.62L214.913 59.534H212.702L219.984 40.086H226.21L215.793 66.431Q214.891 68.708 213.566 70.347Q212.24 71.986 210.497 72.833Q208.753 73.68 206.52 73.68Z"
        "M240.477 64.528Q236.902 64.528 234.081 62.8835Q231.259 61.239 229.615 58.3955Q227.97 55.552 227.97 51.999Q227.97 48.446 229.598 45.6245Q231.226 42.803 234.064 41.1805Q236.902 39.558 240.477 39.558Q243.04 39.558 245.24 40.449Q247.44 41.34 249.035 42.913Q250.63 44.486 251.345 46.609L246.307 48.842Q245.625 47.016 244.069 45.927Q242.512 44.838 240.477 44.838Q238.607 44.838 237.133 45.7565Q235.659 46.675 234.812 48.3085Q233.965 49.942 233.965 52.043Q233.965 54.133 234.812 55.7665Q235.659 57.4 237.133 58.324Q238.607 59.248 240.477 59.248Q242.545 59.248 244.08 58.159Q245.614 57.07 246.307 55.222L251.345 57.51Q250.663 59.523 249.068 61.118Q247.473 62.713 245.273 63.6205Q243.073 64.528 240.477 64.528Z"
        "M255.25 64.0V30.692H261.025V44.794L260.244 43.958Q261.091 41.769 262.994 40.6635Q264.897 39.558 267.438 39.558Q270.111 39.558 272.146 40.702Q274.181 41.846 275.331 43.881Q276.48 45.916 276.48 48.589V64.0H270.705V49.964Q270.705 48.369 270.095 47.236Q269.484 46.103 268.395 45.4705Q267.306 44.838 265.876 44.838Q264.479 44.838 263.368 45.4705Q262.257 46.103 261.641 47.2415Q261.025 48.38 261.025 49.964V64.0Z"
    )
    s = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="Triptych">'
        '<defs>'
        '<clipPath id="hc"><rect width="960" height="440" rx="18"/></clipPath>'
        '<filter id="hblur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="52"/></filter>'
        '<linearGradient id="hbg" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#070c0a"/><stop offset="50%" stop-color="#0d1713"/><stop offset="100%" stop-color="#060a08"/>'
        '</linearGradient>'
        '<linearGradient id="hpane1" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#72e4bd" stop-opacity="0.11"/><stop offset="50%" stop-color="#72e4bd" stop-opacity="0.02"/><stop offset="100%" stop-color="#000000" stop-opacity="0"/>'
        '</linearGradient>'
        '<linearGradient id="hpane2" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#d4ff82" stop-opacity="0.09"/><stop offset="55%" stop-color="#3fc1a8" stop-opacity="0.02"/><stop offset="100%" stop-color="#000000" stop-opacity="0"/>'
        '</linearGradient>'
        '<linearGradient id="hedge" x1="0%" y1="0%" x2="0%" y2="100%">'
        '<stop offset="0%" stop-color="#a8f5dc" stop-opacity="0.32"/><stop offset="50%" stop-color="#72e4bd" stop-opacity="0.08"/><stop offset="100%" stop-color="#72e4bd" stop-opacity="0"/>'
        '</linearGradient>'
        '<linearGradient id="hl" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#7ff7d1"/><stop offset="100%" stop-color="#1ca892"/>'
        '</linearGradient>'
        '<linearGradient id="hm" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#5cd4bc"/><stop offset="100%" stop-color="#2a9d88"/>'
        '</linearGradient>'
        '<linearGradient id="hr" x1="0%" y1="0%" x2="100%" y2="100%">'
        '<stop offset="0%" stop-color="#dcff8f"/><stop offset="100%" stop-color="#6ad878"/>'
        '</linearGradient>'
        '<linearGradient id="htext" x1="0%" y1="0%" x2="0%" y2="100%">'
        '<stop offset="0%" stop-color="#f4f8f6"/><stop offset="100%" stop-color="#c6d2cc"/>'
        '</linearGradient>'
        '<radialGradient id="hvig" cx="50%" cy="50%" r="72%">'
        '<stop offset="45%" stop-color="#000000" stop-opacity="0"/><stop offset="100%" stop-color="#020504" stop-opacity="0.72"/>'
        '</radialGradient>'
        '</defs>'
        '<g clip-path="url(#hc)">'
        f'<rect width="{W}" height="{H}" fill="url(#hbg)"/>'
        # Volumetric emerald & lime light beams
        '<g filter="url(#hblur)">'
        '<polygon points="480,-40 690,-40 430,480 260,480" fill="#1da88e" fill-opacity="0.34"/>'
        '<polygon points="690,-20 840,-20 620,480 480,480" fill="#9be868" fill-opacity="0.18"/>'
        '<ellipse cx="320" cy="215" rx="180" ry="125" fill="#2bc4a2" fill-opacity="0.16"/>'
        '</g>'
        # Sleek diagonal architectural glass panes
        '<polygon points="290,-20 530,-20 260,460 20,460" fill="url(#hpane1)"/>'
        '<polygon points="560,-20 820,-20 550,460 290,460" fill="url(#hpane2)"/>'
        '<line x1="290" y1="-20" x2="20" y2="460" stroke="url(#hedge)" stroke-width="1.2"/>'
        '<line x1="530" y1="-20" x2="260" y2="460" stroke="url(#hedge)" stroke-width="1.2"/>'
        '<line x1="780" y1="-20" x2="510" y2="460" stroke="url(#hedge)" stroke-width="1"/>'
        # Subtle vignette
        f'<rect width="{W}" height="{H}" fill="url(#hvig)"/>'
        # Centered exact vector Triptych logo (scaled 1.85x, centered in 960x440; no filter so every browser renders it in <img>)
        '<g transform="translate(216, 127) scale(1.85)">'
        '<polygon fill="url(#hl)" stroke="#b8ffea" stroke-opacity="0.35" stroke-width="0.6" points="12,45.5 29,35.6 29,67.6 12,77.5"/>'
        '<polygon fill="url(#hm)" stroke="#a8f5e6" stroke-opacity="0.32" stroke-width="0.6" points="37,29 58,16.8 58,72.8 37,85"/>'
        '<polygon fill="url(#hr)" stroke="#eeffbd" stroke-opacity="0.4" stroke-width="0.6" points="66,34.5 84,24.1 84,66.6 66,77"/>'
        f'<path fill="url(#htext)" d="{wordmark}"/>'
        '</g>'
        '</g>'
        f'<rect x="0.75" y="0.75" width="{W-1.5}" height="{H-1.5}" rx="18" fill="none" stroke="{GREEN}" stroke-opacity="0.18" stroke-width="1.5"/>'
    )
    write("hero-triptych.svg", s)


def big_picture():
    # No title: the page around it names it. Drawn on the old grid, moved up by the title's 54px
    W, H = 720, 346
    s = head(W, H, "How Triptych's contracts connect") + '<g transform="translate(0 -54)">'

    # Frames: One set (left) and Shared singletons (right), aligned at top y=132
    s += frame(28, 132, 480, 184, "One set", GREEN)
    s += frame(536, 132, 156, 168, "Shared", AMBER)

    # Helper for sleek rounded orthogonal paths
    def path_el(d, col=FAINT, op=0.85, w=1.4):
        return f'<path d="{d}" fill="none" stroke="{col}" stroke-opacity="{op}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'

    # Lenders -> Market manager, Borrowers -> Position manager
    s += path_el("M145 106 L145 154", BLUE, 0.7) + head_of((145, 146), (145, 160), BLUE)
    s += path_el("M391 106 L391 154", GREEN, 0.7) + head_of((391, 146), (391, 160), GREEN)

    # Market manager <-> Position manager
    s += path_el("M248 188 L288 188", MUTED, 0.85)
    s += head_of((280, 188), (294, 188), MUTED) + head_of((256, 188), (242, 188), MUTED)

    # Position manager -> Adapters bus (rounded branches to x=116, 268, 420)
    s += path_el("M391 216 L391 229 Q391 235 385 235 L122 235 Q116 235 116 241 L116 248", MUTED, 0.7)
    s += path_el("M268 235 L268 248", MUTED, 0.7)
    s += path_el("M391 229 Q391 235 397 235 L414 235 Q420 235 420 241 L420 248", MUTED, 0.7)
    for ax in (116, 268, 420):
        s += head_of((ax, 240), (ax, 254), MUTED)

    # Adapters -> External DEX pools
    for ax in (116, 268, 420):
        s += path_el(f"M{ax} 298 L{ax} 338", MUTED, 0.65) + head_of((ax, 330), (ax, 344), MUTED)

    # Position manager -> Shared (Risk config & Oracle)
    s += path_el("M488 188 L544 188", AMBER, 0.75) + head_of((536, 188), (550, 188), AMBER)
    s += path_el("M522 188 L522 250 Q522 256 528 256 L544 256", AMBER, 0.75) + head_of((536, 256), (550, 256), AMBER)

    # User role pills (filled, subtle accent)
    def pill_chip(x, y, w, label, col):
        return (f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="14" fill="{col}" fill-opacity="0.10" stroke="{col}" stroke-opacity="0.45"/>'
                f'<text x="{x+w/2}" y="{y+18}" text-anchor="middle" class="b" fill="{col}">{esc(label)}</text>')

    s += pill_chip(87, 78, 116, "Lenders", BLUE)
    s += pill_chip(333, 78, 116, "Borrowers", GREEN)

    # Core managers & shared cards
    def card(x, y, w, h, title, sub="", accent=None):
        stroke = accent or GRID
        op = "0.45" if accent else "1"
        out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{PANEL}" stroke="{stroke}" stroke-opacity="{op}"/>'
        ty = y + h / 2 + (4 if not sub else -3)
        out += f'<text x="{x+w/2}" y="{n(ty,1)}" text-anchor="middle" class="b" fill="{TEXT}">{esc(title)}</text>'
        if sub:
            out += f'<text x="{x+w/2}" y="{n(ty+15,1)}" text-anchor="middle" class="l">{esc(sub)}</text>'
        return out

    s += card(48, 160, 194, 56, "Market manager", "lending markets", BLUE)
    s += card(294, 160, 194, 56, "Position manager", "positions, health", GREEN)

    # Adapters inside One set
    for x, name in ((48, "v3 adapter"), (200, "v4 adapter"), (352, "v4 hook adapters")):
        s += card(x, 254, 136, 44, name)

    # Shared contracts
    s += card(550, 162, 128, 52, "Risk config", "limits, fees", AMBER)
    s += card(550, 230, 128, 52, "Oracle", "token prices", AMBER)

    # External DEXes below One set
    for x, name in ((54, "Uniswap v3"), (206, "Uniswap v4"), (358, "Other DEXes")):
        s += (f'<rect x="{x}" y="344" width="124" height="30" rx="15" fill="{PANEL}" stroke="{GRID}" stroke-width="1.2"/>'
              f'<text x="{x+62}" y="363" text-anchor="middle" class="b" fill="{MUTED}">{esc(name)}</text>')
    s += f'<text x="536" y="363" class="f">EXTERNAL DEXES</text>'

    s += "</g>"
    write("arch-big-picture.svg", s)


def sets_diagram():
    W, H = 720, 400
    s = head(W, H, "Core's exchanges share one set of lenders; a new exchange starts in a set of its own, where a failure stays")
    s += f'<text x="28" y="34" class="t">Sets</text><text x="28" y="54" class="s">Core\'s exchanges share its lenders. A new exchange starts in a set of its own. Only three contracts are shared</text>'
    N = 4  # frames: calm, the isolated set fails, calm, calm
    bad = [f == 1 for f in range(N)] + [False]
    s += f'<rect x="40" y="78" width="640" height="34" rx="8" fill="{PANEL}" stroke="{GRID}"/><text x="360" y="100" text-anchor="middle" class="b" fill="{TEXT}">Shared: Factory · Oracle · Risk config</text>'
    for cx in (250, 584):
        s += f'<line x1="{cx}" x2="{cx}" y1="112" y2="140" stroke="{FAINT}" stroke-dasharray="3 4"/>'
    # Core
    s += f'<rect x="40" y="140" width="420" height="206" rx="12" fill="{GREEN}" fill-opacity="0.04" stroke="{GREEN}" stroke-opacity="0.35" stroke-dasharray="5 5"/>'
    s += f'<text x="250" y="162" text-anchor="middle" class="t">Core</text>'
    s += box(170, 176, 160, 40, "Market manager") + f'<line x1="250" x2="250" y1="216" y2="230" stroke="{FAINT}"/>' + box(170, 230, 160, 40, "Position manager")
    for i, name in enumerate(("Uniswap v3", "Uniswap v4", "Fables")):
        x = 56 + i * 134
        s += f'<path d="M250 270 L250 277 L{x+60} 277 L{x+60} 284" fill="none" stroke="{FAINT}"/>' + box(x, 284, 120, 40, name, "adapter")
    s += f'<text x="250" y="372" text-anchor="middle" class="b" fill="{GREEN}" opacity="0">unaffected{when(bad)}</text>'
    # An isolated set
    s += f'<rect x="488" y="140" width="192" height="206" rx="12" fill="{GREEN}" fill-opacity="0.04" stroke="{GREEN}" stroke-opacity="0.35" stroke-dasharray="5 5"/>'
    s += f'<rect x="488" y="140" width="192" height="206" rx="12" fill="{RED}" fill-opacity="0.08" stroke="{RED}" opacity="0">{when(bad)}</rect>'
    s += f'<text x="584" y="162" text-anchor="middle" class="t">A new exchange</text>'
    for j, part in enumerate(("Market manager", "Position manager", "Adapter")):
        s += box(514, 176 + j * 54, 140, 40, part)
        if j:
            s += f'<line x1="584" x2="584" y1="{176+j*54-14}" y2="{176+j*54}" stroke="{FAINT}"/>'
    s += f'<text x="584" y="372" text-anchor="middle" class="b" fill="{RED}" opacity="0">a failure stays here{when(bad)}</text>'
    write("arch-sets.svg", s)


def singleton_diagram():
    W, H = 720, 330
    s = head(W, H, "One contract holds every market; another holds every position")
    s += f'<text x="28" y="34" class="t">Singletons</text><text x="28" y="54" class="s">One contract, many ids. A new market or position is a new id, not a new contract</text>'
    rows = [("Market manager · one contract", ["USDG", "WETH", "NVDA", "new token"], "supply shares", BLUE, 78),
            ("Position manager · one contract", ["Position 1", "Position 2", "Position 3", "new position"], "liquidity units", GREEN, 200)]
    for label, ids, sub, col, y in rows:
        s += frame(40, y, 640, 106, label, col)
        for i, name in enumerate(ids):
            x = 58 + i * 154
            fresh = i == 3
            fade = anim("opacity", [0, 0, 1, 1, 0], [0, 0.3, 0.42, 0.92, 1]) if fresh else ""
            s += box(x, y + 34, 140, 54, ("+ " if fresh else "id: ") + name, sub, col if fresh else None, fade)
    write("arch-singletons.svg", s)


def timelock_diagram():
    W, H = 720, 250
    s = head(W, H, "An admin change is scheduled, waits out the delay in public, then executes")
    s += f'<text x="28" y="34" class="t">Every admin action</text><text x="28" y="54" class="s">Scheduled in public, carried out once the delay has passed</text>'
    y = 100
    s += wire([(190, y + 28), (280, y + 28)], flow=False) + wire([(440, y + 28), (530, y + 28)], flow=False)
    s += box(50, y, 140, 56, "Team") + box(280, y, 160, 56, "Timelock", "the admin") + box(530, y, 140, 56, "Contracts", "factory, risk config…")
    a, b = 0.2, 0.75
    cx = [190, 280, 280, 440, 530, 530]
    t = [0, a, b, b + 0.001, 0.92, 1]
    s += f'<circle r="9" cy="{y+28}" fill="{AMBER}" fill-opacity="0.25">{anim("cx", cx, t)}</circle><circle r="4.5" cy="{y+28}" fill="{AMBER}">{anim("cx", cx, t)}</circle>'
    s += f'<rect x="280" y="{y+70}" width="160" height="6" rx="3" fill="{PANEL}"/><rect x="280" y="{y+70}" height="6" rx="3" fill="{AMBER}" width="0">{anim("width", [0, 0, 160, 160], [0, a, b, 1])}</rect>'
    s += f'<text x="360" y="{y+94}" text-anchor="middle" class="l">the delay</text>'
    for x, label, t0 in ((235, "1. schedule", 0.0), (360, "2. wait, in public", a), (485, "3. execute", b)):
        yy = y - 12 if x != 360 else y + 112
        s += f'<text x="{x}" y="{yy}" text-anchor="middle" class="b" fill="{TEXT}" opacity="0.35">{label}{anim("opacity", [0.35, 0.35, 1, 1], [0, max(t0, 0.001), min(t0 + 0.03, 1), 1])}</text>'
    write("timelock.svg", s)


def sequence(name, title, sub, actors, steps, span=None):
    """A step-by-step diagram. steps: (from, to, label) with actor indexes; from == to is something the actor does
    itself; to None is a note across the diagram. A label starting with "<" is a reply (dashed).
    span: (actor, first step, last step, label), a bar on that actor's line"""
    W, top, row = 720, 132, 38
    H = top + row * len(steps) + 24
    xs = [110 + i * (W - 220) / max(len(actors) - 1, 1) for i in range(len(actors))] if len(actors) > 1 else [W / 2]
    s = head(W, H, title)
    s += f'<text x="28" y="34" class="t">{esc(title)}</text><text x="28" y="54" class="s">{esc(sub)}</text>'
    for x, actor in zip(xs, actors):
        s += f'<line x1="{n(x,1)}" x2="{n(x,1)}" y1="106" y2="{H-18}" stroke="{GRID}"/>'
        s += box(round(x - 62, 1), 74, 124, 32, actor)
    if span:
        who, f, l, label = span
        y0, y1 = top + row * f - 8, top + row * l + 12
        s += f'<rect x="{n(xs[who]-4,1)}" y="{y0}" width="8" height="{y1-y0}" rx="4" fill="{GREEN}" fill-opacity="0.5"/>'
        s += f'<text x="{n(xs[who],1)}" y="{y1+14}" text-anchor="middle" class="f" style="fill:{GREEN}">{esc(label.upper())} UNTIL HERE</text>'
    total = len(steps) + 2
    for i, (f, t, label) in enumerate(steps):
        y = top + row * i
        t0 = (i + 0.6) / total
        s += f'<g opacity="0.3">{anim("opacity", [0.3, 0.3, 1, 1], [0, t0, t0 + 0.02, 1])}'
        reply = label.startswith("<")
        label = esc(label.lstrip("<"))
        if t is None:
            s += f'<rect x="{n(xs[0]-70,1)}" y="{y-16}" width="{n(xs[-1]-xs[0]+140,1)}" height="24" rx="6" fill="{PANEL}"/><text x="{n((xs[0]+xs[-1])/2,1)}" y="{y}" text-anchor="middle" class="l">{label}</text>'
        elif f == t:
            x = xs[f]
            s += f'<circle cx="{n(x,1)}" cy="{y-4}" r="4" fill="{AMBER}"/>'
            left = x > W / 2
            s += f'<text x="{n(x - 12 if left else x + 12,1)}" y="{y}" text-anchor="{"end" if left else "start"}" class="l" style="fill:{AMBER}">{label}</text>'
        else:
            col = MUTED if reply else TEXT
            pad = 4 if xs[t] > xs[f] else -4
            a_, b_ = (xs[f] + pad, y), (xs[t] - pad, y)
            s += f'<line x1="{n(a_[0],1)}" x2="{n(b_[0],1)}" y1="{y}" y2="{y}" stroke="{col}" stroke-width="1.3"{" stroke-dasharray=\"4 4\"" if reply else ""}/>' + head_of(a_, b_, col)
            s += f'<text x="{n((xs[f]+xs[t])/2,1)}" y="{y-7}" text-anchor="middle" class="l" style="fill:{col}">{label}</text>'
        s += "</g>"
    write(name, s)


def sequences():
    sequence("flow-lend.svg", "Lending", "Supply, then withdraw with interest", ["Lender", "Market manager"], [
        (0, 1, "supply(token, amount)"), (1, 1, "add interest up to now"), (1, 0, "<supply shares"),
        (0, None, "later"),
        (0, 1, "redeem(token, shares)"), (1, 1, "add interest up to now"), (1, 0, "<tokens, with interest")])
    sequence("flow-open.svg", "Opening a position", "Liquidity goes into the pool; you receive units of a new id", ["You", "Position manager", "Adapter", "Exchange pool"], [
        (0, 1, "open(range, tokens)"), (1, 2, "place the liquidity"), (2, 3, "add liquidity"), (3, 2, "<liquidity L"),
        (1, 0, "<L units of a new position id")])
    sequence("flow-borrow.svg", "Borrowing", "Tokens out first, then the health check", ["You", "Position manager", "Market manager", "Oracle"], [
        (0, 1, "borrow(position, token, amount)"), (1, 2, "borrow for this position"), (2, 0, "<tokens"),
        (1, 3, "prices"), (1, 1, "health check: reverts below 1.00")])
    sequence("flow-lock.svg", "The lock", "Several actions, one health check at the end", ["Router", "Position manager"], [
        (0, 1, "unlock()"), (1, 0, "<unlockCallback"), (0, 1, "borrow"), (0, 0, "swap"), (0, 1, "open with everything"),
        (0, 1, "<done"), (1, 1, "health check on every position touched"),
        (0, None, "if any check fails, the whole transaction is undone")], span=(1, 0, 6, "locked"))
    sequence("flow-liquidate.svg", "Liquidation", "Seize first, pay before the lock ends", ["Liquidator", "Position manager", "Market manager"], [
        (0, 1, "unlock()"), (0, 1, "liquidate(position, token, amount)"), (1, 1, "check health is below 1.00"),
        (1, 0, "<units worth amount × penalty"), (1, 2, "reduce the debt"), (0, 1, "redeem the units for tokens"),
        (0, 1, "settle: pay the amount + fee"), (1, 1, "check it was paid")], span=(1, 0, 7, "locked"))


if __name__ == "__main__":
    for key in TYPES:
        payoff(key)
    range_diagram(); rate_diagram(); stock_diagram()
    max_leverage_diagram()
    big_picture(); hero_diagram(); sets_diagram(); singleton_diagram(); timelock_diagram(); sequences()
    cs, hs = stress_diagram()
    lo = liquidation_diagram()
    report = {"L": L, "x0": X0, "y0": Y0, "eth_share": X0 * P0 / SIZE, "types": {}}
    for key, (title, _, (dx, dy)) in TYPES.items():
        lp = liq_prices(dx, dy)
        report["types"][key] = {
            "debt_eth": round(dx, 4), "debt_usdg": round(dy, 1), "exposure": round(exposure(P0, dx, dy), 2),
            "health": round(health(P0, dx, dy), 2), "liq": [round(v) if v else None for v in lp],
            "equity": {str(int(p)): round(equity(p, dx, dy)) for p in (2400, 2700, 3000, 3300, 3600)},
        }
    # what a liquidation of the whole debt leaves the long example's owner, at its liquidation price
    _, _, (ldx, ldy) = TYPES["long"]
    coll, owed = value(L, lo), ldx * lo + ldy
    report["liquidation_long"] = {"price": round(lo), "collateral": round(coll), "debt": round(owed), "margin": round(coll - owed),
                                  "penalty": round(owed * (PENALTY - 1)), "kept": round(coll - owed * PENALTY)}
    report["corners_long"] = [(lab, round(c), round(d), round(h, 2)) for (lab, c, d), h in zip(cs, hs)]
    report["max_leverage"] = {("full" if not w else f"±{w*100:.0f}%"): {m: round(max_leverage(w, m), 1) for m in ("long", "balanced", "short")} for w in WIDTHS}
    print(json.dumps(report, indent=1, ensure_ascii=False))
