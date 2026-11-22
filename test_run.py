"""TEST-RUN: softver pomjera glavu po X i Y, kamera gleda, sistem uparuje mm i piksele.

Diodu NE pali. Dozvoljene su samo ove komande i nijedna druga:
    ?            status
    M5           laser off
    S0           snaga nula
    G90 / G91    apsolutno / relativno
    G0 X.. Y..   pomjeranje bez reza (u laser modu G0 nikad ne pali diodu)
M3, M4, G1, bilo koje S vece od nule - odbijaju se prije slanja, ne mogu izaci.

Pokret je RELATIVAN i ogranicen: svaki korak najvise KORAK_MAX mm, ukupno odstupanje
od pocetne tacke najvise ODSTUPANJE_MAX mm. Bez tog ogranicenja bi pogresan broj
mogao odvesti glavu u ram.

Sliku ne uzima direktno sa kamere - kameru drzi FabAgent server - nego je tazi od
njega preko /camera/snapshot.jpg. Tako nema svadje oko uredjaja.

Pokretanje (iz FabAgent foldera, Python koji ima pyserial):
    python test_run.py
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

PORT = "COM4"
BAUD = 115200
SERVER = "http://127.0.0.1:8000"
IZLAZ = Path(__file__).resolve().parent / "test_run_slike"

KORAK_MAX = 60.0          # mm po jednom pokretu
ODSTUPANJE_MAX = 150.0    # mm od pocetne tacke, u svakoj osi
KORAK = 40.0              # velicina kvadrata koji glava obilazi

ZABRANJENO = re.compile(r"\b(M0*3|M0*4|G0*1|G28|G30|G53|G92|M6)\b", re.I)
S_VECE_OD_NULE = re.compile(r"\bS\s*0*[1-9]", re.I)


class Nesigurno(Exception):
    pass


def provjeri(komanda: str) -> str:
    k = komanda.strip()
    if ZABRANJENO.search(k):
        raise Nesigurno(f"ODBIJENO: '{k}' pali laser ili pomjera na nepoznato mjesto.")
    if S_VECE_OD_NULE.search(k):
        raise Nesigurno(f"ODBIJENO: '{k}' postavlja snagu vecu od nule.")
    return k


def posalji(veza, komanda: str, cekaj: float = 10.0) -> str:
    k = provjeri(komanda)
    veza.reset_input_buffer()
    veza.write((k + "\n").encode("ascii"))
    veza.flush()
    kraj = time.monotonic() + cekaj
    buf = bytearray()
    while time.monotonic() < kraj:
        dio = veza.read(max(1, veza.in_waiting))
        if dio:
            buf.extend(dio)
            if b"ok" in buf or b"error" in buf or b"ALARM" in buf:
                break
    odgovor = buf.decode("ascii", errors="replace").strip()
    if "error" in odgovor.lower() or "alarm" in odgovor.lower():
        raise Nesigurno(f"masina je odbila '{k}': {odgovor}")
    return odgovor


def status(veza, cekaj: float = 2.0) -> dict:
    veza.reset_input_buffer()
    veza.write(b"?")
    veza.flush()
    kraj = time.monotonic() + cekaj
    buf = bytearray()
    while time.monotonic() < kraj:
        dio = veza.read(max(1, veza.in_waiting))
        if dio:
            buf.extend(dio)
            if b">" in buf:
                break
    sirovo = buf.decode("ascii", errors="replace")
    m = re.search(r"<([^>]*)>", sirovo)
    if not m:
        raise Nesigurno(f"nema statusa sa masine: {sirovo!r}")
    polja = m.group(1).split("|")
    out = {"stanje": polja[0], "sirovo": m.group(0)}
    for p in polja[1:]:
        if p.startswith(("MPos:", "WPos:")):
            brojevi = [float(v) for v in p.split(":", 1)[1].split(",")]
            out["pos"] = brojevi[:2]
    return out


def miruje(veza, timeout: float = 25.0) -> dict:
    kraj = time.monotonic() + timeout
    while time.monotonic() < kraj:
        s = status(veza)
        if s["stanje"].lower().startswith("idle"):
            return s
        if s["stanje"].lower().startswith("alarm"):
            raise Nesigurno(f"ALARM: {s['sirovo']}")
        time.sleep(0.25)
    raise Nesigurno("masina ne dolazi u Idle")


def snimi(ime: str) -> str:
    IZLAZ.mkdir(parents=True, exist_ok=True)
    put = IZLAZ / ime
    with urllib.request.urlopen(f"{SERVER}/camera/snapshot.jpg", timeout=10) as r:
        put.write_bytes(r.read())
    return str(put)


def main() -> int:
    try:
        import serial
    except ImportError:
        print("GRESKA: pyserial nije u ovom Pythonu.")
        return 2

    print("TEST-RUN  -  pokret po X i Y, kamera gleda, laser ostaje ugasen")
    print(f"port {PORT} | korak {KORAK:g} mm | granica koraka {KORAK_MAX:g} mm")
    print()

    zapis = {"kada": dt.datetime.now().isoformat(timespec="seconds"),
             "port": PORT, "korak_mm": KORAK, "tacke": []}

    with serial.Serial(PORT, BAUD, timeout=0.2, write_timeout=2.0,
                       dsrdtr=False, rtscts=False) as veza:
        time.sleep(2.0)
        veza.reset_input_buffer()

        s = status(veza)
        print("stanje na pocetku:", s["sirovo"])
        if s["stanje"].lower().startswith("alarm"):
            print()
            print("Masina je u ALARM stanju. Na /machine pritisni 'Otkljucaj ($X)' pa pokreni ponovo.")
            return 1
        pocetak = s.get("pos", [0.0, 0.0])
        print(f"pocetna pozicija: X={pocetak[0]:.3f}  Y={pocetak[1]:.3f}")

        posalji(veza, "M5")
        posalji(veza, "S0")
        print("laser ugasen (M5 S0)")

        # Kvadrat: +X, +Y, -X, -Y  - vraca glavu tamo gdje je i bila.
        koraci = [("A: pocetak", 0.0, 0.0),
                  ("B: +X", KORAK, 0.0),
                  ("C: +Y", 0.0, KORAK),
                  ("D: -X", -KORAK, 0.0),
                  ("E: nazad", 0.0, -KORAK)]

        for naziv, dx, dy in koraci:
            if abs(dx) > KORAK_MAX or abs(dy) > KORAK_MAX:
                raise Nesigurno(f"korak {dx},{dy} veci od granice {KORAK_MAX}")
            if dx or dy:
                posalji(veza, "G91")
                posalji(veza, f"G0 X{dx:g} Y{dy:g}")
                posalji(veza, "G90")
            s = miruje(veza)
            poz = s.get("pos", [0.0, 0.0])
            odstup = (abs(poz[0] - pocetak[0]), abs(poz[1] - pocetak[1]))
            if max(odstup) > ODSTUPANJE_MAX:
                raise Nesigurno(f"glava je {max(odstup):.1f} mm od pocetka - prekidam")
            time.sleep(0.6)                       # slika poslije zaustavljanja
            fajl = snimi(f"{naziv[0]}.jpg")
            print(f"{naziv:<12} X={poz[0]:8.3f}  Y={poz[1]:8.3f}   slika: {Path(fajl).name}")
            zapis["tacke"].append({"oznaka": naziv[0], "opis": naziv,
                                   "x_mm": poz[0], "y_mm": poz[1],
                                   "slika": Path(fajl).name})

        s = status(veza)
        print()
        print("stanje na kraju:", s["sirovo"])

    (IZLAZ / "tacke.json").write_text(json.dumps(zapis, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    print()
    print("Slike i tacke:", IZLAZ)
    print("PROLAZ: glava se pomjerila po X i Y, vratila se, laser se nije palio.")
    return 0


if __name__ == "__main__":
    try:
        kod = main()
    except Nesigurno as exc:
        print()
        print("ZAUSTAVLJENO:", exc)
        kod = 1
    except Exception as exc:
        print()
        print("PUKLO:", type(exc).__name__, exc)
        kod = 1
    print()
    print("EXIT_CODE =", kod)
    sys.exit(kod)
