"""Razgovor se pamti dok se posao ne odobri; dogovorene postavke idu u posao; posao se otvara na radnom ekranu."""

import re

import pytest
from fastapi.testclient import TestClient

from fabagent.core import config as C
from fabagent.web.app import create_app

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

NALOG = "graviraj moju sliku 120 x 160 mm na sperplocu, sivi tonovi"
STANJE_RE = re.compile(r'name="stanje" value="([A-Za-z0-9_\-=]+)"')
TOKEN_RE = re.compile(r'name="token" value="([a-f0-9]*)"')
NASTAVLJEN = "Nastavljen je razgovor"


def slika_bajtovi() -> bytes:
    rng = np.random.default_rng(11)
    img = rng.integers(20, 55, size=(320, 240, 3), dtype=np.uint8)
    img[60:260, 60:180] = rng.integers(195, 240, size=(200, 120, 3), dtype=np.uint8)
    return cv2.imencode(".png", img)[1].tobytes()


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FABAGENT_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def klijent(data_dir):
    return TestClient(create_app())


def korak(klijent, stranica, unos, token="", fajl_ime="", files=None):
    r = klijent.post("/razgovor", data={"stanje": STANJE_RE.search(stranica).group(1), "unos": unos,
                                        "token": token, "fajl_ime": fajl_ime}, files=files)
    assert r.status_code == 200, r.text[:300]
    return r.text


def do_postavki(klijent):
    """Nalog + slika + interval 0.15 + 'brzina 100 snaga 35 prolaza 2' -> razgovor je spreman za 'Napravi posao'."""
    t = korak(klijent, klijent.get("/razgovor").text, NALOG,
              files={"fajl": ("motiv.png", slika_bajtovi(), "image/png")})
    token = TOKEN_RE.search(t).group(1)
    for unos in ("0.15", "brzina 100 snaga 35 prolaza 2"):
        t = korak(klijent, t, unos, token=token, fajl_ime="motiv.png")
    assert "Napravi posao" in t
    return t, token


def napravi(klijent, t, token):
    r = klijent.post("/razgovor/napravi", follow_redirects=False,
                     data={"stanje": STANJE_RE.search(t).group(1), "token": token, "fajl_ime": "motiv.png"})
    assert r.status_code == 303, r.text[:400]
    return r.headers["location"].split("job=")[1]


def test_prvo_otvaranje_je_prazno_a_poslije_unosa_razgovor_ostaje(klijent):
    prvi = klijent.get("/razgovor").text
    assert NASTAVLJEN not in prvi
    korak(klijent, prvi, NALOG)
    ponovo = klijent.get("/razgovor").text               # napustio stranicu pa se vratio
    assert NASTAVLJEN in ponovo and "graviraj moju sliku" in ponovo
    assert STANJE_RE.search(ponovo)                        # i dalje se moze nastaviti


def test_razgovor_ostaje_i_nakon_ponovnog_pokretanja_servera(klijent, data_dir):
    t, token = do_postavki(klijent)
    novi_server = TestClient(create_app())
    t2 = novi_server.get("/razgovor").text
    assert NASTAVLJEN in t2 and "motiv.png" in t2 and "Napravi posao" in t2
    assert TOKEN_RE.search(t2).group(1) == token           # priloženi fajl je i dalje vezan za razgovor


def test_novi_razgovor_brise_sacuvani(klijent):
    korak(klijent, klijent.get("/razgovor").text, NALOG)
    prazan = klijent.get("/razgovor?novi=1").text
    assert NASTAVLJEN not in prazan and "graviraj moju sliku" not in prazan
    assert NASTAVLJEN not in klijent.get("/razgovor").text


def test_oštećen_zapis_ne_ruši_stranicu(klijent, data_dir):
    korak(klijent, klijent.get("/razgovor").text, NALOG)
    (data_dir / "razgovor_tekuci.json").write_text("{ovo nije json", encoding="utf-8")
    r = klijent.get("/razgovor")
    assert r.status_code == 200 and NASTAVLJEN not in r.text


def test_dogovorene_postavke_idu_u_posao_i_na_radni_ekran(klijent):
    t, token = do_postavki(klijent)
    job = napravi(klijent, t, token)
    sloj = klijent.get(f"/api/jobs/{job}/layers").json()["layers"]["ENGRAVE"]
    assert (sloj["speed_mm_s"], sloj["power_pct"], sloj["passes"], sloj["interval_mm"]) == (100.0, 35.0, 2, 0.15)

    w = klijent.get(f"/api/ws/job/{job}").json()
    assert w["ok"] and w["job"]["id"] == job and w["job"]["status"] == "preview"
    assert w["layers"] == [{"index": 0, "name": "ENGRAVE", "mode": "Fill", "speed": 6000.0, "power": 35.0, "passes": 2,
                            "interval": 0.15, "output": True, "show": True}]
    slika, = w["images"]
    assert slika["data"].startswith("data:image/png;base64,") and slika["layer"] == 0
    assert slika["w_mm"] == 120.0 and slika["opts"]["mode"] == "grayscale"
    assert slika["opts"]["power_min_pct"] > 0                # min snaga sivih tonova iz sloja slike ide sa slikom


def test_razgovor_i_posao_ostaju_povezani_do_odobrenja(klijent):
    t, token = do_postavki(klijent)
    job = napravi(klijent, t, token)
    nakon = klijent.get("/razgovor").text
    assert NASTAVLJEN in nakon and f"/radni?job={job}" in nakon       # veza razgovor -> radni ekran
    assert klijent.post(f"/api/jobs/{job}/approve", json={}).json()["status"] == "approved"
    posle = klijent.get("/razgovor").text                              # posao odobren = razgovor je zavrsen
    assert NASTAVLJEN not in posle and "Prilozi fajl" in posle


def test_vektorski_posao_se_otvara_na_radnom_ekranu(klijent):
    r = klijent.post("/api/build", json={"type": "laser", "template": "privesak",
                                         "params": C.LASER_TEMPLATES["privesak"].example})
    job = r.json()["job_id"]
    w = klijent.get(f"/api/ws/job/{job}").json()
    assert w["ok"] and w["items"] and w["images"] == []
    assert all(it["d"].startswith("M") for it in w["items"])
    kodovi = {ly["index"]: ly for ly in w["layers"]}
    assert kodovi and set(kodovi) <= {0, 1, 2}
    assert {it["layer"] for it in w["items"]} <= set(kodovi)            # svaki oblik ima postavke svog sloja
    assert w["layers"][-1]["name"] == "CUT" or all(ly["name"] != "CUT" for ly in w["layers"])   # rez ide zadnji


def test_nepostojeci_posao_na_radnom_ekranu_daje_gresku(klijent):
    r = klijent.get("/api/ws/job/nema-takvog")
    assert r.status_code == 422 and r.json()["ok"] is False
    assert klijent.get("/radni?job=nema-takvog").status_code == 200    # stranica se ipak otvara (prazan ekran + poruka)
