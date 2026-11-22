"""Provjera test mreze kroz FabAgent kod, bez lasera: napravi G-code za mrezu reza i
mrezu gravure (razmak iz mjerenja.py) i ispise sta u njemu stoji. Nista se ne snima."""
import re
import sys
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
sys.path.insert(0, str(KORIJEN))
from fabagent.core import config as C  # noqa: E402
from fabagent.laser import mjerenja as M  # noqa: E402
from fabagent.laser import test_mreza as TM  # noqa: E402

print(f"Izmjereni razmak linija gravure: {M.GRAVURA_RAZMAK_IZABRAN_MM} mm")
print(f"Mreza reza (mjerenja.py): brzine {M.REZ_BRZINE_MM_MIN}, {M.rez_tabela_teksta()}")
print(f"Gravura 16000 mm/min: {M.GRAVURA_MREZA[16000]}")
print()
for ime, gravura in (("REZ", False), ("GRAVURA", True)):
    cel = TM.celije([250, 350, 450] if not gravura else [8000, 10000, 12000],
                    [80, 90, 100], prolaza=1, strana_mm=10, razmak_mm=3)
    if gravura:
        nc = TM.gcode(cel, materijal=M.MATERIJAL, debljina_mm=3, puna_ispuna=True,
                      interval_mm=M.GRAVURA_RAZMAK_IZABRAN_MM)
    else:
        nc = TM.gcode(cel, materijal=M.MATERIJAL, debljina_mm=3, puna_ispuna=False)
    s_vals = sorted({int(x) for x in re.findall(r"S(\d+)", nc)})
    komande = sorted({ln.split()[0] for ln in nc.splitlines() if ln.strip() and not ln.startswith(";")})
    print(f"{ime}: celija {len(cel)}, linija G-code {len(nc.splitlines())}, "
          f"S vrijednosti {s_vals[:3]}..{s_vals[-3:]} (S max {int(C.GRBL_S_MAX)}), komande {komande}")
    if gravura:
        ys = []
        for ln in nc.splitlines():
            m = re.search(r"Y(-?\d+\.?\d*)", ln)
            if m and ln.startswith("G1"):
                ys.append(float(m.group(1)))
        koraci = sorted({round(abs(b - a), 3) for a, b in zip(ys, ys[1:]) if 0 < abs(b - a) < 1})
        print(f"         razmaci izmedju linija u G-code-u (mm): {koraci[:5]}")

print()
print("CELIJA 50 x 5 mm (kao LightBurn mreza operatera), 8000 mm/min, 60 %, razmak 0.2 mm:")
cel = TM.celije([8000], [60], prolaza=1, strana_mm=50, visina_mm=5, razmak_mm=3)
nc = TM.gcode(cel, materijal=M.MATERIJAL, debljina_mm=3, puna_ispuna=True,
              interval_mm=M.GRAVURA_RAZMAK_IZABRAN_MM)
g1 = [ln for ln in nc.splitlines() if ln.startswith("G1")]
xs = [float(re.search(r"X(-?\d+\.?\d*)", ln).group(1)) for ln in nc.splitlines() if ln.startswith(("G0", "G1")) and "X" in ln]
print(f"  linija gravure (G1): {len(g1)}, X od {min(xs):g} do {max(xs):g} mm -> duzina linije {max(xs) - min(xs):g} mm")
print(f"  S i F u linijama: {sorted(set(re.findall(r'S\d+ F\d+', chr(10).join(g1))))}")
print(f"  air assist: M8 {'DA' if 'M8' in nc else 'NE'}, M9 {'DA' if 'M9' in nc else 'NE'}")
ok = TM.gcode_okvir(TM.izvjestaj(cel))
oxs = [float(v) for v in re.findall(r"X(-?\d+\.?\d*)", ok)]
oys = [float(v) for v in re.findall(r"Y(-?\d+\.?\d*)", ok)]
print(f"  Frame okvir: {max(oxs) - min(oxs):g} x {max(oys) - min(oys):g} mm")
