"""Citanje mašine preko USB-a. SAMO upiti, nijedna komanda koja pokrece ili pali.

Salje iskljucivo:
    ?    - trenutni status (stanje i pozicija)
    $$   - ispis postavki GRBL-a

Ne salje G-kod, ne pali laser, ne pomjera ose. $H, G0, G1, M3, M4 se ovdje ne
pojavljuju i ne mogu se poslati.

Cilj: naci COM port, potvrditi da je GRBL s druge strane, i procitati $130 i
$131 - stvarne granice puta po X i Y, koje su u alatu do sada bile DEKLARISANE
sa stranice proizvodjaca, a ne izmjerene.
"""

from __future__ import annotations

import sys
import time

DOZVOLJENO = ("?", "$$")          # nista drugo se ne salje, nikad
BAUD = 115200
VAZNE = {
    "$30": "max S vrijednost (snaga)",
    "$32": "laser mod (1 = ukljucen)",
    "$100": "koraka po mm, X",
    "$101": "koraka po mm, Y",
    "$110": "max brzina X (mm/min)",
    "$111": "max brzina Y (mm/min)",
    "$130": "MAX PUT X (mm)",
    "$131": "MAX PUT Y (mm)",
}


def posalji(veza, komanda: str, cekaj: float = 2.0) -> str:
    if komanda not in DOZVOLJENO:
        raise SystemExit(f"ODBIJENO: '{komanda}' nije upit. Ovaj skript salje samo {DOZVOLJENO}.")
    veza.reset_input_buffer()
    veza.write(komanda.encode("ascii") if komanda == "?" else (komanda + "\n").encode("ascii"))
    veza.flush()
    kraj = time.monotonic() + cekaj
    buf = bytearray()
    while time.monotonic() < kraj:
        dio = veza.read(max(1, veza.in_waiting))
        if dio:
            buf.extend(dio)
            if komanda == "?" and b">" in buf:
                break
            if komanda == "$$" and b"ok" in buf:
                break
    return buf.decode("ascii", errors="replace")


def main() -> int:
    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        print("GRESKA: pyserial nije instaliran u ovom Python okruzenju.")
        print("Pokreni sa .venv iz UNIFIED foldera (tamo pyserial postoji).")
        return 2

    print("pyserial:", serial.__version__)
    portovi = list(list_ports.comports())
    print()
    print(f"Pronadjeno portova: {len(portovi)}")
    for p in portovi:
        print(f"  {p.device:<8} {p.description}  [{p.hwid}]")
    if not portovi:
        print()
        print("NEMA NI JEDNOG COM PORTA.")
        print("Provjeri: je li laser upaljen, je li USB kabl u racunaru,")
        print("i je li instaliran drajver (AlgoLaser obicno CH340 ili CP210x).")
        return 1

    for p in portovi:
        print()
        print("=" * 66)
        print(f"PORT {p.device}")
        print("=" * 66)
        try:
            with serial.Serial(p.device, BAUD, timeout=0.2, write_timeout=2.0,
                               dsrdtr=False, rtscts=False) as veza:
                time.sleep(2.0)                      # ploca se predstavi nakon otvaranja
                uvod = veza.read(veza.in_waiting or 1).decode("ascii", errors="replace")
                if uvod.strip():
                    print("predstavio se:", uvod.strip().splitlines()[0][:80])

                status = posalji(veza, "?")
                print("odgovor na '?':", status.strip()[:120] or "(nista)")
                if "<" not in status:
                    print("-> ovo ne lici na GRBL. Sljedeci port.")
                    continue

                print()
                print("Citam postavke ($$):")
                postavke = posalji(veza, "$$", cekaj=4.0)
                nadjeno = {}
                for red in postavke.splitlines():
                    red = red.strip()
                    if red.startswith("$") and "=" in red:
                        kljuc, _, vr = red.partition("=")
                        nadjeno[kljuc.strip()] = vr.split()[0].strip()
                if not nadjeno:
                    print("  (nista nije procitano)")
                    print("  sirovo:", postavke.strip()[:200])
                    continue
                for kljuc, opis in VAZNE.items():
                    if kljuc in nadjeno:
                        print(f"  {kljuc:<6} = {nadjeno[kljuc]:<12} {opis}")
                print()
                print("  SVE POSTAVKE:")
                def broj(k):
                    try:
                        return int(k.lstrip("$"))
                    except ValueError:
                        return 9999
                for kljuc in sorted(nadjeno, key=broj):
                    print(f"    {kljuc:<7} = {nadjeno[kljuc]}")
                print(f"  (ukupno: {len(nadjeno)})")

                x, y = nadjeno.get("$130"), nadjeno.get("$131")
                print()
                if x and y:
                    print("=" * 66)
                    print(f"STVARNE GRANICE:  X = {x} mm   Y = {y} mm")
                    print("=" * 66)
                    print("Ovo upisi u config.py umjesto deklarisanih vrijednosti.")
                else:
                    print("$130/$131 nisu u ispisu - ova ploca ih mozda ne nudi.")
                return 0
        except Exception as exc:
            print(f"ne mogu otvoriti/citati {p.device}: {type(exc).__name__}: {exc}")

    print()
    print("Ni jedan port nije odgovorio kao GRBL.")
    return 1


if __name__ == "__main__":
    kod = main()
    print()
    print("EXIT_CODE =", kod)
    sys.exit(kod)
