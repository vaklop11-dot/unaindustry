"""Uporedi LightBurn G-code trake (Desktop/lightburn_traka_8000_60_02.gc) sa FabAgent
G-code-om iste trake (50 x 5 mm, 8000 mm/min, 60 %, razmak 0.2). Laser se ne dira."""
import re
import sys
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
sys.path.insert(0, str(KORIJEN))
from fabagent.core import config as C  # noqa: E402
from fabagent.laser import test_mreza as TM  # noqa: E402


def opis(ime, t):
    kom = [ln.split(";")[0].strip() for ln in t.splitlines()]
    kom = [k for k in kom if k]
    s = re.findall(r"S(\d+)", t)
    gori = [k for k in kom if re.search(r"S[1-9]", k)]
    print(f"{ime}:")
    print(f"  M3: {'DA' if any(re.match(r'M3\b', k) for k in kom) else 'NE'}   "
          f"M4: {'DA' if any(re.match(r'M4\b', k) for k in kom) else 'NE'}   "
          f"M8: {'DA' if 'M8' in kom else 'NE'}   M9: {'DA' if 'M9' in kom else 'NE'}")
    print(f"  S vrijednosti: {sorted(set(int(x) for x in s))}, F: {sorted(set(re.findall(r'F(\d+)', t)))}")
    print(f"  linija koje gore: {len(gori)}")


lb = Path.home() / "Desktop" / "lightburn_traka_8000_60_02.gc"
opis("LIGHTBURN", lb.read_text(encoding="utf-8", errors="replace"))
cel = TM.celije([8000], [60], strana_mm=50, visina_mm=5, pocetak_x_mm=10 + C.engrave_overscan_mm(8000 / 60))
fa = TM.gcode(cel, puna_ispuna=True, interval_mm=0.2)
opis("FABAGENT", fa)
print(f"  zalet FabAgent: {C.engrave_overscan_mm(8000 / 60):.3f} mm (LightBurn: 6.667 mm)")
zal = [ln for ln in fa.splitlines() if ln.startswith("G1") and " S0 " in ln]
print(f"  primjer linije ispune:")
for ln in fa.splitlines():
    if ln.startswith(("G0", "G1")):
        print("   ", ln)
        if ln.count("S600"):
            break
