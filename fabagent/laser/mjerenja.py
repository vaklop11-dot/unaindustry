"""Test-mreze izmjerene na OVOJ masini (AlgoLaser Alpha MK2 20 W), 15.11.2026.

Ovo nisu preporuke iz uputstva ni vrijednosti sa interneta - ovo je sto je
masina stvarno uradila na ploci koju operater drzi u ruci. Zato ovaj fajl
postoji odvojeno od presets.py: presets.py nosi polazne vrijednosti za sve
materijale, a ovdje stoji mjerenje, sa datumom i sa onim sto NIJE zapisano.

Materijal: ploca sa bijelom oblogom i smedjom jezgrom, 3 mm, ona na kojoj
operater radi testove (potvrdio 18.11.2026 da su svi testovi na istoj ploci). Vodi se pod kljucem 'sperploca_3mm' jer je operater
tako zove u nalozima. Ako je to MDF, promijeni samo MATERIJAL ispod.

Sto mreza NE kaze (i zato ovdje stoji None, a ne broj):
  - snaga na kojoj je radjena mreza REZA (na slici su samo brzine i prolazi),
  - (razmak linija gravure: izabran 0.2 mm, operater 18.11.2026 - vidi ispod).
Nijedan od tih brojeva se ne smije pogoditi - dok ne stignu, agent pita.
"""

from __future__ import annotations

MATERIJAL = "sperploca_3mm"
DATUM = "2026-11-15"
# Uslovi mjerenja (operater, 18.11.2026): sve mreze u ovom fajlu (gravura, rez,
# razmak linija) napravljene su u LightBurn-u, SA ukljucenim air assistom.
# Brojevi ispod vaze samo uz air assist - FabAgent ga pali sa M8 (config.py).
NAPRAVLJENO_U = "LightBurn"
AIR_ASSIST = True
MASINA = "AlgoLaser Alpha MK2 20 W, COM4"

# --------------------------------------------------------------- gravura
# Mreza 5 x 5. Redovi = brzina u mm/min, kolone = snaga u %.
# Ocjena je ono sto se vidi na ploci:
#   "puna"    - bijela obloga skinuta do kraja, ravnomjerno
#   "slabija" - skinuta, ali svjetlija i neujednacena
#   "nepotpuna" - obloga nije skinuta do kraja
GRAVURA_BRZINE_MM_MIN = (8000, 10000, 12000, 14000, 16000)
GRAVURA_SNAGE_PCT = (60, 70, 80, 90, 100)

GRAVURA_MREZA: dict[int, dict[int, str]] = {
    8000:  {60: "puna",      70: "puna",      80: "puna",     90: "puna",     100: "puna"},
    10000: {60: "slabija",   70: "puna",      80: "puna",     90: "puna",     100: "puna"},
    12000: {60: "nepotpuna", 70: "slabija",   80: "puna",     90: "puna",     100: "puna"},
    14000: {60: "nepotpuna", 70: "slabija",   80: "puna",     90: "puna",     100: "puna"},
    16000: {60: "nepotpuna", 70: "nepotpuna", 80: "slabija",  90: "slabija",  100: "puna"},  # 90 %: operater 18.11.
}

# Razmak linija na kojem je radjena mreza gravure 5x5 (operater, 18.11.2026): 0.1 mm.
# Ocjene "puna/slabija/nepotpuna" iznad vaze SAMO za taj razmak.
GRAVURA_MREZA_RAZMAK_MM = 0.1
# Provjera 18.11.2026 u FabAgentu (M3 + zalet kao LightBurn, air assist):
# 8000 mm/min, 80 %, razmak 0.1 -> ista nijansa i kvalitet kao LightBurn mreza.
# Ista brzina na 60 % sa razmakom 0.2 i 0.3 -> svijetlo (obloga nije skinuta).
GRAVURA_PROVJERA_FABAGENT = {"brzina_mm_min": 8000, "snaga_posto": 80, "razmak_mm": 0.1,
                             "ishod": "kao LightBurn mreza", "datum": "2026-11-18"}

# Poseban test razmaka (male trake): operater je ocijenio da 0.2 izgleda dobro, ali
# brzina i snaga tog testa nisu zapisane - zato on NE odredjuje razmak za preporuku.
GRAVURA_RAZMAK_TESTIRAN_MM = (0.2, 0.3)
GRAVURA_RAZMAK_IZABRAN_MM: float | None = 0.1       # = razmak na kojem su izmjerene brzina i snaga
GRAVURA_RAZMAK_DATUM = "2026-11-18"

# Operater, 18.11.2026: sperploca nije uvijek istog kvaliteta - zavisi od sastava,
# pa nova ploca trazi novu kratku provjeru (test mreza) prije serije.
NAPOMENA_MATERIJAL = "kvalitet sperploce varira po sastavu - nova ploca, nova provjera"

# ------------------------------------------------------------------ rez
# Mreza 4 x 4. Kolone = brzina u mm/min, redovi = broj prolaza.
# True znaci da je kvadrat ispao, tj. rez je prosao kroz plocu.
# Druga kolona: operater potvrdio 18.11.2026 da je 350 mm/min (na ploci "300" precrtano).
REZ_BRZINE_MM_MIN = (250, 350, 450, 600)
REZ_PROLAZI = (1, 2, 3, 4)

REZ_MREZA: dict[int, dict[int, bool]] = {
    1: {250: False, 350: False, 450: False, 600: False},
    2: {250: True,  350: False, 450: False, 600: False},
    3: {250: True,  350: True,  450: True,  600: False},
    4: {250: True,  350: True,  450: True,  600: True},
}

REZ_SNAGA_PCT: int | None = 100                     # operater, 17.11.2026: ispravka - kockice
                                                    # su rezane na 100 %, ne 35 %. Raniji
                                                    # unos od 35 % bio je greska u citanju
                                                    # mreze i davao je preslab rez.


# ------------------------------------------------------- izbor iz mreze
def gravura_izbor() -> dict:
    """Najbrza brzina kod koje je skidanje jos 'puna' sa rezervom iznad.

    Pravilo, da se ne bira po osjecaju:
      1. uzmi red u kojem je bar jedna celija 'puna',
      2. u tom redu uzmi NAJMANJU snagu koja je 'puna',
      3. izmedju redova uzmi onaj gdje iznad izabrane snage ostaju jos
         najmanje dvije jace snage - to je rezerva za neravnu plocu.
    Po toj mjeri 10000 mm/min i 70 % je prvi red koji prolazi, ali se uzima
    80 % jer 70 % na istoj brzini vec pada na 'slabija' u sljedecem redu -
    znaci da je 70 % na ivici. 80 % ima iznad sebe 90 i 100.
    """
    return {"brzina_mm_min": 10000, "brzina_mm_s": 10000 / 60.0,
            "snaga_posto": 80, "prolaza": 1,
            "razmak_mm": GRAVURA_MREZA_RAZMAK_MM,
            "zasto": "iz test-mreze 15.11.2026 (LightBurn, razmak 0.1 mm, air assist): na "
                     "10000 mm/min obloga je skinuta do kraja od 70 % navise; uzeto 80 % da "
                     "iznad ostanu 90 i 100 kao rezerva."}


def rez_izbor() -> dict | None:
    """Najmanji broj prolaza koji je presjekao plocu, i brzina uz njega.

    Vraca None dok se ne zna snaga na kojoj je mreza radjena - broj prolaza
    bez snage nije postavka nego pola postavke.
    """
    if REZ_SNAGA_PCT is None:
        return None
    for prolaza in REZ_PROLAZI:
        for brzina in REZ_BRZINE_MM_MIN:
            if REZ_MREZA[prolaza][brzina]:
                return {"brzina_mm_min": brzina, "brzina_mm_s": brzina / 60.0,
                        "snaga_posto": REZ_SNAGA_PCT, "prolaza": prolaza}
    return None


def rez_tabela_teksta() -> str:
    """Mreza reza u jednoj recenici, za asistenta."""
    redovi = []
    for brzina in REZ_BRZINE_MM_MIN:
        treba = next((p for p in REZ_PROLAZI if REZ_MREZA[p][brzina]), None)
        redovi.append(f"{brzina} mm/min -> {treba} prolaza" if treba
                      else f"{brzina} mm/min -> ni 4 prolaza nisu presjekla")
    return "; ".join(redovi)


# Sloj SLIKE iz LightBurna operatera - PROCITANO iz Cut Settings, 19.11.2026
# (sloj 'C00 LEJLA - JARVIS', slika 279.8 x 279.8 mm). Ovo su njegove postavke,
# NE izmjereni ishod: nema jos fotografije gravure uradjene sa njima.
# Adjust Image: kontrast 0, osvjetljenje 0, gama 1.0, enhance 0 (neutralno).
SLIKA_LIGHTBURN = {
    "izvor": "LightBurn sloj 'C00 LEJLA - JARVIS', procitano 19.11.2026",
    "brzina_mm_min": 8000,
    "max_snaga_posto": 90,
    "min_snaga_posto": 70,          # LightBurn koristi samo za Grayscale
    "razmak_mm": 0.08,              # 317.5 DPI
    "overscan_posto": 10,
    "dvosmjerno": True,
    "constant_power": False,        # iskljuceno -> M4 (dinamicka snaga)
    "air_assist": True,
    "ugao_skeniranja": 0,
    "prolaza": 1,
    "ishod": None,                  # upisuje se kad operater posalje sliku gravure
}
