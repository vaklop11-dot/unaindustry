"""Sklopivi lampion od tri paralelna prstena (zadnji, srednji sa vijencem, prednji).

Konstrukcija (dimenzije su udio poluprecnika R, pa model raste s promjerom):
  * tri prstena promjera D, otvor 0.75 R; srednji ima otvoren samo gornji dio, a u donjem
    dijelu (webu) gravirani bozicni vijenac sa tri svjetla,
  * svaki prsten ima dva donja jezicka (x = +-0.30 R) i jedan gornji,
  * baza: zaobljena ploca sa 6 proreza (3 ravni x 2 jezicka) i sjediste za LED svijecu,
  * kruna: mala ploca sa 3 proreza za gornje jezicke,
  * razmak izmedju prstenova = razmak_panela_mm (po osi Y baze).
Prorez = sirina jezicka + zazor, visina = debljina + zazor (isti zazor kao burence).
Dekor je SCORE (linija): uze, pahulje, vijenac. Rez je CUT.
Dijelovi se rasporedjuju na ploce radne povrsine (nesting).
"""

from __future__ import annotations

import math

import numpy as np
from svgpathtools import parse_path

from fabagent.core import config as C
from fabagent.core import geometry2d as g2
from fabagent.core.decisions import DecisionLog
from fabagent.core.errors import InvalidGeometry, InvalidParam
from fabagent.core.validator import ValidatedParams, raise_violations, require_range
from fabagent.laser.design import LaserDesign
from fabagent.laser.nesting import Part, pack
from fabagent.laser.presets import MaterialPreset, require_cut

NAME = "lampion"

# udjeli poluprecnika R (iz odobrenog crteza sa R = 100 mm)
OTVOR = 0.75
TAB_X = 0.30            # polozaj donjih jezickova
TAB_HW = 0.07           # polusirina donjeg jezicka
TOP_HW = 0.06           # polusirina gornjeg jezicka
CHORD_Y = 0.15          # visina tetive otvora srednjeg prstena
UZE_VANJSKI, UZE_UNUTARNJI = 0.98, 0.77
UZE_OD, UZE_DO = 0.81, 0.94
UZE_KORAK_STEP = 4.5

_WREATH_HALF = [
    "M0,0 C30,-16 62,-18 96,-10 C66,0 66,4 96,14 C62,18 30,14 0,0 Z",
    "M8,2 C34,-6 58,-7 88,-2",
    "M30,-9 l6,-7 M46,-10 l6,-8 M62,-9 l6,-8 M30,9 l6,7 M46,10 l6,8 M62,9 l6,8",
    "M100,8 q14,-10 30,-4 q-8,6 -2,12 q-12,2 -14,-2 q-10,4 -14,-6 Z",
]
_WREATH_CENTER = [
    "M0,10 C-42,-16 -52,32 -14,38 C0,40 0,26 0,20 Z",
    "M0,10 C42,-16 52,32 14,38 C0,40 0,26 0,20 Z",
    "M-4,20 C-10,54 -18,74 -28,92 C-14,88 -6,84 0,76 C6,84 14,88 28,92 C18,74 10,54 4,20 Z",
]


def _ang(x: float, y: float) -> float:
    return math.degrees(math.atan2(y, x)) % 360.0


def _arc(R: float, a0: float, a1: float, step_deg: float = 1.5) -> list[tuple[float, float]]:
    n = max(2, int(abs(a1 - a0) / step_deg) + 1)
    return [(R * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             R * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def outline(R: float, tab_depth: float) -> np.ndarray:
    """Krug sa tri jezicka: dva donja (+-TAB_X) i jedan gornji. Koordinate centrirane u (0,0)."""
    cx, hw, thw = TAB_X * R, TAB_HW * R, TOP_HW * R
    yb = R + tab_depth

    def yat(x):
        return math.sqrt(R * R - x * x)
    tabs = [
        (_ang(cx + hw, yat(cx + hw)), _ang(cx - hw, yat(cx - hw)), [(cx + hw, yb), (cx - hw, yb)]),
        (_ang(-cx + hw, yat(-cx + hw)), _ang(-cx - hw, yat(-cx - hw)), [(-cx + hw, yb), (-cx - hw, yb)]),
        (_ang(-thw, -yat(thw)), _ang(thw, -yat(thw)), [(-thw, -yb), (thw, -yb)]),
    ]
    tabs.sort(key=lambda t: t[0])
    pts: list[tuple[float, float]] = []
    cur = 0.0
    for lo, hi, rect in tabs:
        pts += _arc(R, cur, lo)
        pts += rect
        cur = hi
    pts += _arc(R, cur, 360.0)
    return g2.dedupe(np.array(pts, dtype=float))


def upper_opening(R: float) -> np.ndarray:
    """Otvor samo gornjeg dijela (luk oko vrha + tetiva); donji dio ostaje web."""
    Ri, ch = OTVOR * R, CHORD_Y * R
    xr = math.sqrt(Ri * Ri - ch * ch)
    a0, a1 = _ang(-xr, ch), _ang(xr, ch) + 360.0
    pts = _arc(Ri, a0, a1, 2.0)
    pts += [(-xr, ch)]
    return g2.dedupe(np.array(pts, dtype=float))


def _sample(d: str, scale: float, dx: float, dy: float, mirror: bool = False):
    """SVG path (u jedinicama crteza sa R=100) -> (zatvoreni prstenovi, otvorene linije) u mm."""
    rings, lines = [], []
    for sub in parse_path(d).continuous_subpaths():
        pts = []
        for seg in sub:
            for t in np.linspace(0.0, 1.0, 14):
                z = seg.point(float(t))
                pts.append((z.real, z.imag))
        arr = np.array(pts, dtype=float)
        if mirror:
            arr[:, 0] *= -1
        arr = arr * scale + np.array([dx, dy])
        (rings if sub.isclosed() else lines).append(g2.dedupe(arr) if sub.isclosed() else arr)
    return rings, lines


def wreath(R: float) -> tuple[list[np.ndarray], list[np.ndarray], list[np.ndarray]]:
    """Vijenac uklopljen u mrezu (donji segment kruga ispod tetive): mjeri se, skalira i centrira."""
    k = R / 100.0
    rings, lines = [], []
    for mirror in (True, False):
        for d in _WREATH_HALF:
            r, l = _sample(d, 1.0, 0.0, 0.0, mirror)
            rings += r
            lines += l
    for d in _WREATH_CENTER:
        r, l = _sample(d, 1.0, 0.0, 0.0)
        rings += r
        lines += l
    balls = [np.array([sign * 62.0, 36.0]) for sign in (1, -1)]
    allp = np.vstack(rings + lines + [b + np.array(d) for b in balls for d in ((-11, -11), (11, 11))])
    x0, y0 = allp.min(axis=0)
    x1, y1 = allp.max(axis=0)
    Ri, ch = OTVOR * R, CHORD_Y * R
    marg = C.CUT_ENGRAVE_CLEARANCE_MM + 2.0
    top = ch + marg
    # sirina dostupna na donjem rubu vijenca: kruznica otvora - margina
    best = 0.0
    for sc in np.linspace(0.05 * k, 1.0 * k, 96):
        w, h = (x1 - x0) * sc, (y1 - y0) * sc
        bottom = top + h
        if bottom > Ri - marg:
            continue
        half_at_bottom = math.sqrt(max(Ri * Ri - bottom * bottom, 0.0)) - marg
        if w / 2 <= half_at_bottom and w / 2 <= Ri - marg:
            best = sc
    if best <= 0:
        raise InvalidGeometry("lampion: promjer je premali za gravuru vijenca; povecajte promjer_mm")
    cx, cy = (x0 + x1) / 2, y0
    def tf(a):
        return (a - np.array([cx, cy])) * best + np.array([0.0, top])
    return [g2.dedupe(tf(r)) for r in rings], [tf(l) for l in lines], [tf(b) for b in balls]


def snowflake(cx: float, cy: float, s: float) -> list[np.ndarray]:
    arm = [[(0, 0), (0, -0.84 * s)]]
    for y, bx, by in ((0.28, 0.16, 0.14), (0.52, 0.20, 0.18), (0.72, 0.12, 0.12)):
        arm += [[(0, -y * s), (-bx * s, -(y + by) * s)], [(0, -y * s), (bx * s, -(y + by) * s)]]
    out = []
    for k in range(6):
        a = math.radians(60 * k)
        c, sn = math.cos(a), math.sin(a)
        for seg in arm:
            out.append(np.array([[cx + x * c - y * sn, cy + x * sn + y * c] for x, y in seg], dtype=float))
    return out


def rope(R: float, avoid: list[tuple[float, float, float]] | None = None) -> tuple[list[np.ndarray], list[np.ndarray]]:
    rings = [g2.circle(0, 0, UZE_VANJSKI * R), g2.circle(0, 0, UZE_UNUTARNJI * R)]
    lines = []
    a = 0.0
    while a < 360.0:
        r = math.radians(a)
        a += UZE_KORAK_STEP
        tick = np.array([[UZE_OD * R * math.cos(r), UZE_OD * R * math.sin(r)],
                         [UZE_DO * R * math.cos(r), UZE_DO * R * math.sin(r)]])
        if any(np.min(np.linalg.norm(tick[:, None] - np.array([[ax, ay]]), axis=2)) < ar + 1.5
               for ax, ay, ar in (avoid or [])):
            continue   # pahulja zauzima to mjesto: ne gravirati dvaput
        lines.append(tick)
    return rings, lines


def _rect(cx, cy, w, h) -> np.ndarray:
    return np.array([[cx - w / 2, cy - h / 2], [cx + w / 2, cy - h / 2],
                     [cx + w / 2, cy + h / 2], [cx - w / 2, cy + h / 2]], dtype=float)


def _rounded_rect(w: float, h: float, r: float) -> np.ndarray:
    pts = []
    for (cx, cy, a0) in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
        for i in range(9):
            a = math.radians(a0 + 90 * i / 8)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return np.array(pts, dtype=float)


def _panel(kind: str, R: float, t: float) -> Part:
    cut = [outline(R, 3 * t)]
    score_r, score_l = [], []
    if kind == "middle":
        cut.append(upper_opening(R))
        wr, wl, balls = wreath(R)
        score_r += wr
        score_l += wl
        for b in balls:
            cut.append(g2.circle(float(b[0]), float(b[1]), max(0.03 * R, C.LASER_MIN_HOLE_DIAMETER_MM / 2)))
    else:
        cut.append(g2.circle(0, 0, OTVOR * R))
    k = R / 100.0
    avoid = []
    for fx, fy, s in ((-30, -83, 9), (30, -83, 9), (0, -87, 8)):
        score_l += snowflake(fx * k, fy * k, s * k)
        avoid.append((fx * k, fy * k, 0.84 * s * k))
    rr, rl = rope(R, avoid)
    score_r += rr
    score_l += rl
    part = Part(f"prsten_{kind}", cut, score_r, allow_rotate=True)
    part.lines = score_l
    return part


def build(p: ValidatedParams, preset: MaterialPreset, log: DecisionLog) -> list[LaserDesign]:
    require_cut(preset)
    D, gap, t = p["promjer_mm"], p["razmak_panela_mm"], p["debljina_mm"]
    if preset.thickness_mm is None or abs(preset.thickness_mm - t) > C.GEOMETRY_EPS_MM:
        raise InvalidParam(f"debljina_mm: {t:g} mm ne odgovara materijalu '{preset.key}' "
                           f"({preset.thickness_mm} mm); jezicci i prorezi zavise od stvarne debljine")
    R = D / 2
    clr = C.BARREL_SLOT_CLEARANCE_MM
    wall = C.LASER_MIN_WALL_MM
    raise_violations(NAME, [
        require_range(NAME, "razmak_panela_mm", gap, t + clr + wall, None,
                      note="izmedju proreza u bazi mora ostati zid"),
        require_range(NAME, "promjer_mm", D, None, C.LASER_WORK_AREA_MM[1] - 2 * C.LASER_DOC_PADDING_MM - 6 * t,
                      note="prsten sa jezicima mora stati na plocu radne povrsine"),
    ])
    slot_w = 2 * TAB_HW * R + clr
    top_w = 2 * TOP_HW * R + clr
    slot_h = t + clr

    ys = (-gap, 0.0, gap)
    base_w, base_h = 1.8 * R, 2 * gap + 26.0
    base_cut = [_rounded_rect(base_w, base_h, 10.0)]
    for y in ys:
        for sx in (-TAB_X, TAB_X):
            base_cut.append(_rect(base_w / 2 + sx * R, base_h / 2 + y, slot_w, slot_h))
    seat_r = min(TAB_X * R - slot_w / 2 - 1.0, base_h / 2 - 1.0, 23.0)
    base_seat = [g2.circle(base_w / 2, base_h / 2, seat_r)]
    base = Part("baza", base_cut, base_seat)

    crown_h = 2 * gap + 24.0
    crown_cut = [_rounded_rect(2 * TOP_HW * R + 10.0, crown_h, 6.0)]
    for y in ys:
        crown_cut.append(_rect(TOP_HW * R + 5.0, crown_h / 2 + y, top_w, slot_h))
    crown = Part("kruna", crown_cut)

    parts = [_panel("zadnji", R, t), _panel("middle", R, t), _panel("prednji", R, t), base, crown]
    log.record("geometrija", f"lampion D={D:g} mm, tri prstena, razmak {gap:g} mm, debljina {t:g} mm",
               prorez_mm=[round(slot_w, 3), round(slot_h, 3)], baza_mm=[round(base_w, 1), round(base_h, 1)])

    sw, sh = C.LASER_WORK_AREA_MM
    placements, sheets = pack(parts, sw, sh, C.NEST_GAP_MM, C.LASER_DOC_PADDING_MM)
    log.record("raspored", f"{len(parts)} dijelova na {sheets} ploca {sw:g}x{sh:g} mm",
               dijelovi={pl.part.name: [pl.sheet + 1, round(pl.x, 2), round(pl.y, 2), pl.rotated]
                         for pl in placements})
    designs = [LaserDesign(sw, sh) for _ in range(sheets)]
    for pl in placements:
        cut = [pl.transform(r) for r in pl.part.cut]
        designs[pl.sheet].add("CUT", cut[1:], f"{pl.part.name}_unutra")
        designs[pl.sheet].add("CUT", cut[:1], pl.part.name)
        designs[pl.sheet].add("SCORE", [pl.transform(r) for r in pl.part.engrave], f"{pl.part.name}_dekor",
                              otvorene=[pl.transform(l) for l in getattr(pl.part, "lines", [])])
    return designs
