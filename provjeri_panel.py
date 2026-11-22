"""Pita POKRENUTI FabAgent server (127.0.0.1:8000) za 'Provjeru prije Starta' svakog posla,
isto kao stranica Laser. Nista se ne mijenja i laser se ne dira."""
import json
import urllib.error
import urllib.request
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
uk = gres = 0
for d in sorted((KORIJEN / "jobs").iterdir()):
    if not (d / "job.json").is_file():
        continue
    try:
        r = urllib.request.urlopen(f"http://127.0.0.1:8000/api/jobs/{d.name}/provjera", timeout=60)
        data = json.loads(r.read().decode("utf-8"))
        st = data.get("stavke", [])
        oznake = " ".join(f"{s['kljuc']}:{s['status'][:3]}" for s in st)
        print(f"HTTP {r.status}  {d.name[:40]:40}  {oznake}")
        for s in st:
            if s["status"] != "ok":
                print(f"          {s['status']:10} {s['tekst'][:110]}")
        uk += 1
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}  {d.name[:40]:40}  {e.read().decode('utf-8', 'replace')[:120]}")
        gres += 1 if e.code >= 500 else 0
        uk += 1
    except Exception as e:  # noqa: BLE001
        print(f"GRESKA {d.name}: {type(e).__name__}: {e}")
        gres += 1
print(f"\nUkupno poslova: {uk}, gresaka servera (500 ili bez odgovora): {gres}")
