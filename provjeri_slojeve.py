"""Pokrene FabAgent fix_svg nad SVG fajlom i ispise koliko kontura ide u koji sloj.
Pokretanje: PROVJERI SLOJEVE.bat (bez argumenta -> izvor posla 102921-3mm-svg)."""
import sys
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
sys.path.insert(0, str(KORIJEN))
from fabagent.core.svg_fixer import fix_svg  # noqa: E402

put = Path(sys.argv[1]) if len(sys.argv) > 1 else \
    KORIJEN / "jobs" / "20261118-181233-svg_upload-4f7789" / "izvor.svg"
res = fix_svg(put.read_bytes(), put.name)
print(f"Fajl: {put}")
print(f"Velicina: {res.width_mm:.1f} x {res.height_mm:.1f} mm")
for sloj, lista in (res.layers or {}).items():
    print(f"  {sloj:8} kontura: {len(lista)}")
print(f"  otvorenih putanja: {len(res.open_paths or [])}")
print("Blokira:", res.report.blocking or "nista")
print("Prije popravke (zapis posla): CUT 0, ENGRAVE 976")
