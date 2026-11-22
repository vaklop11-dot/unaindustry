"""Mjeri gdje FabAgent lanac gubi vrijeme, crtez po crtez, za JEDNU arhivu.

Pokretanje:  PROFILIRAJ ARHIVU.bat  (prevuci arhivu na .bat, ili bez argumenta -> prva u NAPRAVITI)
Nista se ne mijenja osim izvjestaja profil_izvjestaj.txt. Laser se ne dira.
"""
from __future__ import annotations

import cProfile
import faulthandler
import io
import pstats
import sys
import time
from pathlib import Path

KORIJEN = Path(__file__).resolve().parent
if str(KORIJEN) not in sys.path:
    sys.path.insert(0, str(KORIJEN))

from fabagent.core import arhiva as AR                  # noqa: E402
from fabagent.core import config as C                   # noqa: E402
from fabagent.core.converter import IMAGE_EXT, convert  # noqa: E402
from fabagent.core.svg_fixer import fix_svg             # noqa: E402
from fabagent.laser import dijeljenje as DJ             # noqa: E402

CRTEZ_EXT = (".svg", ".dxf", ".pdf")

# sav ispis ide i u profil_log.txt - trag ostaje i ako se prozor zatvori ili program padne
_LOG = open(KORIJEN / "profil_log.txt", "a", encoding="utf-8", buffering=1)


class _Tee:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def write(self, x):
        self.a.write(x)
        self.b.write(x)
        return len(x)

    def flush(self):
        self.a.flush()
        self.b.flush()


sys.stdout = _Tee(sys.stdout, _LOG)


def jedan(ime: str, podaci: bytes, L: list[str]) -> None:
    t = {}
    print("    -> convert", flush=True)
    t0 = time.perf_counter()
    try:
        conv = convert(ime, podaci, dxf_units="mm")
    except Exception as exc:  # noqa: BLE001
        L.append(f"  PAD convert  {type(exc).__name__}: {str(exc)[:90]}")
        return
    t["convert"] = time.perf_counter() - t0
    print(f"    -> fix_svg (convert {t['convert']:.1f}s, SVG {len(conv.svg)//1024} KB)", flush=True)
    t0 = time.perf_counter()
    try:
        res = fix_svg(conv.svg, ime)
    except Exception as exc:  # noqa: BLE001
        L.append(f"  PAD fix_svg  {type(exc).__name__}: {str(exc)[:90]}  "
                 f"(convert {t['convert']:.1f}s)")
        return
    t["fix_svg"] = time.perf_counter() - t0
    n_kont = sum(len(v) for v in (res.layers or {}).values())
    n_otv = len(res.open_paths or [])
    W, H = C.LASER_WORK_AREA_MM
    status = "OK" if res.design is not None else "PAD"
    detalj = f"{res.width_mm:.0f}x{res.height_mm:.0f} mm"
    if res.design is None and (res.width_mm > W or res.height_mm > H):
        print(f"    -> dijeljenje (fix_svg {t['fix_svg']:.1f}s)", flush=True)
        t0 = time.perf_counter()
        otv = {"CUT": list(res.open_paths or [])} if res.open_paths else {}
        kom = DJ.komadi(res.layers, otv)
        table, prev = DJ.rasporedi(kom, float(W), float(H))
        t["dijeljenje"] = time.perf_counter() - t0
        if table and not prev:
            status, detalj = "PLOCE", detalj + f" -> {len(table)} ploca"
        else:
            vel = ", ".join(f"{k.sirina:.0f}x{k.visina:.0f}" for k in prev[:5])
            detalj += f" | prevelik komad (mm): {vel}"
    elif res.design is None:
        detalj += " | " + "; ".join((res.report.blocking or ["nepoznato"])[:2])[:120]
    vr = "  ".join(f"{k} {v:.1f}s" for k, v in t.items())
    L.append(f"  {status:5} {detalj}")
    L.append(f"        kontura {n_kont}, otvorenih {n_otv}, ulaz {len(podaci)//1024} KB | {vr}")


def main() -> int:
    if len(sys.argv) > 1:
        put = Path(sys.argv[1])
    else:
        put = Path.home() / "Desktop" / "NAPRAVITI" / "102782_Candy-box Basket heart.zip"
    L = [f"PROFIL: {put}", ""]
    sp = AR.spisak(put)
    crtezi = [u for u in sp["unosi"] if u["ext"] in CRTEZ_EXT and u["ext"] not in IMAGE_EXT]
    print(f"Arhiva: {put.name}  crteza: {len(crtezi)}", flush=True)
    # ako program padne, stek pada ide u profil_log.txt
    faulthandler.enable(file=_LOG)
    print(f"\n===== {time.strftime('%d.%m. %H:%M:%S')} =====")
    prof = cProfile.Profile()
    uk0 = time.perf_counter()
    for i, u in enumerate(crtezi, 1):
        print(f"[{i}/{len(crtezi)}] {u['ime']}", flush=True)
        ime, podaci = AR.izvadi(put, u["ime"])
        L.append(f"{u['ime']}")
        t0 = time.perf_counter()
        prof.enable()
        jedan(ime, podaci, L)
        prof.disable()
        L.append(f"        UKUPNO {time.perf_counter() - t0:.1f}s")
        print("\n".join(L[-3:]), flush=True)
    L.append("")
    L.append(f"SVE ZAJEDNO: {time.perf_counter() - uk0:.1f}s")
    L.append("")
    L.append("NAJSKUPLJE FUNKCIJE (kumulativno, prvih 30):")
    s = io.StringIO()
    pstats.Stats(prof, stream=s).sort_stats("cumulative").print_stats(30)
    L.append(s.getvalue())
    s = io.StringIO()
    pstats.Stats(prof, stream=s).sort_stats("tottime").print_stats(20)
    L.append("NAJSKUPLJE FUNKCIJE (vlastito vrijeme, prvih 20):")
    L.append(s.getvalue())
    izl = KORIJEN / "profil_izvjestaj.txt"
    izl.write_text("\n".join(L), encoding="utf-8")
    print(f"\nGOTOVO. Izvjestaj: {izl}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
