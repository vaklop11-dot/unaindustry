"""Provjera lanca Razgovor -> Laser kroz FabAgent kod, BEZ odobravanja i bez lasera.
Za svaki posao u jobs/ pozove isto sto pozivaju Laser stranica (designs, on_bed)
i odobravanje (_revalidate). Nista se ne mijenja."""
import sys
import traceback
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
sys.path.insert(0, str(KORIJEN))
from fabagent.web.jobs import JobStore  # noqa: E402

store = JobStore(KORIJEN)
ok = pad = 0
for d in sorted(store.jobs_dir.iterdir()):
    if not (d / "job.json").is_file():
        continue
    try:
        rec = store.get(d.name)
    except Exception as exc:  # noqa: BLE001
        print(f"{d.name}: ne cita se ({exc})")
        continue
    if not store.is_laser_job(rec):
        continue
    koraci = []
    try:
        des = store.designs(rec)
        koraci.append(f"Laser stranica OK ({len(des)} dizajn)")
        store.on_bed(rec)
        if not rec.get("blocking"):
            store._revalidate(rec)
            koraci.append("odobravanje bi proslo")
        else:
            koraci.append("blokira: " + "; ".join(rec["blocking"])[:80])
        ok += 1
        print(f"OK   {rec['slug']:28} [{rec['status']}] " + " | ".join(koraci))
    except Exception as exc:  # noqa: BLE001
        pad += 1
        print(f"PAD  {rec['slug']:28} [{rec['status']}] {type(exc).__name__}: {str(exc)[:110]}")
print(f"\nUkupno: prolazi {ok}, pada {pad}")
