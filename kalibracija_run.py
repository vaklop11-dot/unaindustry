"""KALIBRACIJA: masina sama nauci gdje je na slici kamere, pa to provjeri.

Postupak, bez paljenja diode:
  1. $H     - masina nadje nulu na krajnjim prekidacima ($22=1)
  2. glava ode na 4 tacke daleko jednu od druge, unutar soft limita ($20=1)
  3. na svakoj tacki se glava pomjeri +5 pa -5 mm po X i snime se dvije slike;
     razlika te dvije slike pokazuje SAMO glavu, jer portal pri pokretu po X
     miruje. Teziste razlike je glava na trazenoj tacki (pomak je simetrican).
  4. iz 4 para (piksel, mm) racuna se matrica slika -> mm
  5. PROVJERA: glava ode na petu tacku koju matrica nije vidjela; racuna se
     gdje bi po matrici trebala biti i poredi sa onim gdje zaista jeste.
     Greska se ispisuje u milimetrima. Bez te provjere kalibracija je tvrdnja.

Dioda se ne pali: M3, M4, G1 i S vece od nule se odbijaju prije slanja.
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
KORIJEN = Path(__file__).resolve().parent
IZLAZ = KORIJEN / "kalibracija_slike"
KALIB = KORIJEN / "kamera" / "kalibracija.json"

# Pravougaonik na kojem se uci. Ne mora pokriti cijeli hod: homografija ravne
# ploce vrijedi i izvan cetiri naucene tacke. Mora stati u kadar kamere.
# Mjereno na ovoj masini: 1.69 px/mm po X, pa 400 mm trazi 676 px a kamera ima 640 -
# cijeli hod po X ne stane. Zato je X uzi, a Y moze siri.
X_OD, X_DO = 60.0, 280.0
Y_OD, Y_DO = 60.0, 340.0
TRZAJ_MM = 12.0            # pomak po X kojim se glava izdvaja na slici
SMIRAJ_S = 0.7

ZABRANJENO = re.compile(r"\b(M0*3|M0*4|G0*1|G28|G30|G53|G92|M6)\b", re.I)
S_VECE = re.compile(r"\bS\s*0*[1-9]", re.I)


class Nesigurno(Exception):
    pass


def provjeri(k: str) -> str:
    k = k.strip()
    if ZABRANJENO.search(k) or S_VECE.search(k):
        raise Nesigurno(f"ODBIJENO prije slanja: {k!r}")
    return k


def posalji(veza, komanda: str, cekaj: float = 15.0) -> str:
    k = provjeri(komanda)
    veza.reset_input_buffer()
    veza.write((k + "\n").encode("ascii"))
    veza.flush()
    kraj = time.monotonic() + cekaj
    buf = bytearray()
    while time.monotonic() < kraj:
        d = veza.read(max(1, veza.in_waiting))
        if d:
            buf.extend(d)
            if b"ok" in buf or b"error" in buf or b"ALARM" in buf:
                break
    o = buf.decode("ascii", errors="replace").strip()
    if "error" in o.lower() or "alarm" in o.lower():
        raise Nesigurno(f"masina odbila {k!r}: {o}")
    return o


def status(veza, cekaj: float = 2.0) -> dict:
    veza.reset_input_buffer()
    veza.write(b"?")
    veza.flush()
    kraj = time.monotonic() + cekaj
    buf = bytearray()
    while time.monotonic() < kraj:
        d = veza.read(max(1, veza.in_waiting))
        if d:
            buf.extend(d)
            if b">" in buf:
                break
    m = re.search(r"<([^>]*)>", buf.decode("ascii", errors="replace"))
    if not m:
        raise Nesigurno("nema statusa sa masine")
    polja = m.group(1).split("|")
    out = {"stanje": polja[0], "sirovo": m.group(0)}
    for p in polja[1:]:
        if p.startswith(("MPos:", "WPos:")):
            out["pos"] = [float(v) for v in p.split(":", 1)[1].split(",")][:2]
    return out


def miruje(veza, timeout: float = 90.0) -> dict:
    kraj = time.monotonic() + timeout
    while time.monotonic() < kraj:
        s = status(veza)
        st = s["stanje"].lower()
        if st.startswith("idle"):
            return s
        if st.startswith("alarm"):
            raise Nesigurno(f"ALARM: {s['sirovo']}")
        time.sleep(0.3)
    raise Nesigurno("masina ne dolazi u Idle")


def snimi(ime: str):
    IZLAZ.mkdir(parents=True, exist_ok=True)
    put = IZLAZ / ime
    with urllib.request.urlopen(f"{SERVER}/camera/snapshot.jpg", timeout=10) as r:
        put.write_bytes(r.read())
    return put


POVRSINA_MIN = 150          # manje od ovoga je sum
POVRSINA_MAX = 6000         # vece od ovoga nije glava nego kabl ili promjena svjetla


def _ucitaj_sivo(put: Path, cv2, np):
    s = cv2.imread(str(put))
    if s is None:
        raise Nesigurno(f"ne mogu procitati {put.name}")
    g = cv2.cvtColor(s, cv2.COLOR_BGR2GRAY).astype(np.float32)
    # Webcam sam mijenja ekspoziciju izmedju snimaka; bez izjednacavanja
    # razlika hvata promjenu svjetla po cijeloj slici umjesto glave.
    sr = float(g.mean())
    return g * (128.0 / sr if sr > 1.0 else 1.0)


def glava_na_slici(put_a: Path, put_b: Path, cv2, np):
    """Teziste razlike dvije slike = glava.

    Portal pri pokretu po X miruje, pa bi razlika trebala pokazati samo glavu.
    U praksi se javljaju jos dvije stvari: promjena ekspozicije kamere i kabl
    koji se njise. Zato se svjetlo izjednacava, a mrlje van ocekivane velicine
    se odbacuju - kabl daje mrlju od preko 20000 px, glava oko 500-3000.
    """
    a = _ucitaj_sivo(put_a, cv2, np)
    b = _ucitaj_sivo(put_b, cv2, np)
    d = cv2.GaussianBlur(cv2.absdiff(a, b), (7, 7), 0).astype(np.uint8)
    _, m = cv2.threshold(d, 25, 255, cv2.THRESH_BINARY)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, stats, cent = cv2.connectedComponentsWithStats(m)
    kandidati = [(int(stats[i, cv2.CC_STAT_AREA]), float(cent[i][0]), float(cent[i][1]))
                 for i in range(1, n)]
    dobri = [k for k in kandidati if POVRSINA_MIN <= k[0] <= POVRSINA_MAX]
    if not dobri:
        najvece = sorted((k[0] for k in kandidati), reverse=True)[:3]
        raise Nesigurno(
            f"glava se ne prepoznaje na {put_a.name}/{put_b.name}. "
            f"Mrlje: {najvece or 'nema'}. Ako su velike, to je kabl ili svjetlo, "
            f"ne glava; ako nema nijedne, glava nije u kadru kamere na toj tacki.")
    povrsina, px, py = max(dobri)
    return (px, py, povrsina)


def _konveksan(tacke, np) -> bool:
    """Cetiri tacke moraju ciniti konveksan cetverougao; inace je bar jedna promasena.

    Vektorski proizvod se racuna rucno: numpy 2.x je izbacio np.cross za 2D.
    """
    def kriz(u, v):
        return u[0] * v[1] - u[1] * v[0]

    p = [(float(x), float(y)) for x, y in tacke]
    znakovi = []
    for i in range(4):
        a, b, c = p[i], p[(i + 1) % 4], p[(i + 2) % 4]
        znakovi.append(kriz((b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])))
    return all(z > 0 for z in znakovi) or all(z < 0 for z in znakovi)


def izmjeri(veza, cv2, np, oznaka: str, x: float, y: float):
    """Odvede glavu na (x,y) i vrati piksel na kojem se vidi."""
    posalji(veza, "G90")
    posalji(veza, f"G0 X{x:.3f} Y{y:.3f}")
    s = miruje(veza)
    time.sleep(SMIRAJ_S)
    posalji(veza, "G91")
    posalji(veza, f"G0 X{TRZAJ_MM:g}")
    miruje(veza)
    time.sleep(SMIRAJ_S)
    pa = snimi(f"{oznaka}_a.jpg")
    posalji(veza, f"G0 X{-2 * TRZAJ_MM:g}")
    miruje(veza)
    time.sleep(SMIRAJ_S)
    pb = snimi(f"{oznaka}_b.jpg")
    posalji(veza, f"G0 X{TRZAJ_MM:g}")
    miruje(veza)
    posalji(veza, "G90")
    px, py, povrsina = glava_na_slici(pa, pb, cv2, np)
    stvarno = s.get("pos", [x, y])
    print(f"  {oznaka}: mm ({stvarno[0]:7.2f}, {stvarno[1]:7.2f})  ->  "
          f"piksel ({px:6.1f}, {py:6.1f})  [{povrsina} px]")
    return (px, py), (stvarno[0], stvarno[1])


def main() -> int:
    try:
        import serial
    except ImportError:
        print("GRESKA: pyserial nije u ovom Pythonu.")
        return 2
    try:
        import cv2
        import numpy as np
    except ImportError:
        print("GRESKA: opencv/numpy nisu u ovom Pythonu.")
        return 2

    print("KALIBRACIJA KAMERE  -  masina uci gdje je na slici")
    print(f"port {PORT} | X {X_OD:g}..{X_DO:g} | Y {Y_OD:g}..{Y_DO:g} mm | trzaj {TRZAJ_MM:g} mm | laser ostaje ugasen")
    print()

    with serial.Serial(PORT, BAUD, timeout=0.2, write_timeout=2.0,
                       dsrdtr=False, rtscts=False) as veza:
        time.sleep(2.0)
        veza.reset_input_buffer()
        s = status(veza)
        print("stanje:", s["sirovo"])
        if s["stanje"].lower().startswith("alarm"):
            print("otkljucavam ($X)...")
            posalji(veza, "$X")

        print()
        print("HOMING ($H) - jedini pokret preko cijelog stola...")
        posalji(veza, "$H", cekaj=90.0)
        s = miruje(veza)
        hx, hy = s.get("pos", [0.0, 0.0])
        print(f"nula nadjena: X={hx:.3f}  Y={hy:.3f}")

        posalji(veza, "M5")
        posalji(veza, "S0")

        # Smjer prema unutrasnjosti stola: od ugla u kojem je homing zavrsio.
        ux = -1.0 if hx > 200.0 else 1.0
        uy = -1.0 if hy > 200.0 else 1.0
        x_lo, x_hi = hx + ux * X_OD, hx + ux * X_DO
        y_lo, y_hi = hy + uy * Y_OD, hy + uy * Y_DO
        print(f"radna mreza: X {min(x_lo,x_hi):.0f}..{max(x_lo,x_hi):.0f}  "
              f"Y {min(y_lo,y_hi):.0f}..{max(y_lo,y_hi):.0f} mm")
        print()

        mete = [("P1", x_lo, y_lo), ("P2", x_hi, y_lo),
                ("P3", x_hi, y_hi), ("P4", x_lo, y_hi)]
        pikseli, milimetri = [], []
        for oznaka, x, y in mete:
            p, m = izmjeri(veza, cv2, np, oznaka, x, y)
            pikseli.append(p)
            milimetri.append(m)

        if not _konveksan(pikseli, np):
            raise Nesigurno(
                "cetiri tacke ne cine konveksan cetverougao, znaci bar jedna je "
                f"promasena: {[(round(a), round(b)) for a, b in pikseli]}. "
                "Kalibracija se NE upisuje.")

        src = np.array(pikseli, dtype=np.float32)
        dst = np.array(milimetri, dtype=np.float32)
        M = cv2.getPerspectiveTransform(src, dst)

        print()
        print("PROVJERA na tacki koju matrica nije vidjela:")
        cx, cy = (x_lo + x_hi) / 2.0, (y_lo + y_hi) / 2.0
        pv, mv = izmjeri(veza, cv2, np, "PROVJERA", cx, cy)
        tacka = np.array([[[pv[0], pv[1]]]], dtype=np.float32)
        predvidjeno = cv2.perspectiveTransform(tacka, M)[0][0]
        greska = float(np.hypot(predvidjeno[0] - mv[0], predvidjeno[1] - mv[1]))
        print(f"  matrica kaze:  ({predvidjeno[0]:7.2f}, {predvidjeno[1]:7.2f}) mm")
        print(f"  masina kaze:   ({mv[0]:7.2f}, {mv[1]:7.2f}) mm")
        print(f"  GRESKA:        {greska:.2f} mm")

        posalji(veza, "G90")
        posalji(veza, f"G0 X{x_lo:.3f} Y{y_lo:.3f}")
        miruje(veza)

    slika = cv2.imread(str(IZLAZ / "P1_a.jpg"))
    h, w = slika.shape[:2]
    KALIB.parent.mkdir(parents=True, exist_ok=True)
    zapis = {
        "points_px": [[float(a), float(b)] for a, b in pikseli],
        "frame_size": [int(w), int(h)],
        "area_mm": [400.0, 400.0],
        "matrix": [[float(v) for v in red] for red in M],
        "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": (f"masina {PORT}, homing $H, 4 tacke "
                   f"X {X_OD:g}-{X_DO:g} Y {Y_OD:g}-{Y_DO:g} mm, provjera {greska:.2f} mm"),
    }
    KALIB.write_text(json.dumps(zapis, ensure_ascii=False, indent=2), encoding="utf-8")
    print()
    print("kalibracija upisana:", KALIB)
    print("slike:", IZLAZ)
    print()
    if greska <= 5.0:
        print(f"PROLAZ: slika se podudara sa glavom, odstupanje {greska:.2f} mm.")
        return 0
    print(f"PAZI: odstupanje {greska:.2f} mm je veliko. Kalibracija je upisana, ali")
    print("prije rada provjeri da kamera nije pomjerena izmedju snimaka.")
    return 1


if __name__ == "__main__":
    try:
        kod = main()
    except Nesigurno as exc:
        print()
        print("ZAUSTAVLJENO:", exc)
        kod = 1
    except Exception as exc:
        import traceback
        print()
        traceback.print_exc()
        kod = 1
    print()
    print("EXIT_CODE =", kod)
    sys.exit(kod)
