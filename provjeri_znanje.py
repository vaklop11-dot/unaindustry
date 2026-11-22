"""Ispise sta asistent FabAgenta zna o mjerenjima i razmaku linija (isti tekst kao u Razgovoru)."""
import sys
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
sys.path.insert(0, str(KORIJEN))
from fabagent.core import razgovor as RZ  # noqa: E402

st = RZ.novo()
for pitanje in ("sta je izmjereno na masini", "koji razmak linija za gravuru"):
    print(f"PITANJE: {pitanje}")
    print("ASISTENT:", RZ.odgovor_na_pitanje(st, pitanje))
    print()
