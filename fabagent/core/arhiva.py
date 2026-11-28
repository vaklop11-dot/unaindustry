"""Citanje ZIP arhiva sa diska - bez raspakivanja i bez kopiranja.

Zasto postoji: paketi crteza stizu kao arhive od 30 MB do 15 GB. Kroz formu za
upload ne mogu proci (granica je 10 MB), a raspakivanje bi zauzelo desetine
gigabajta i zatrpalo disk. ZIP na kraju nosi spisak svega sto je u njemu, pa se
taj spisak moze procitati za djelic sekunde i na arhivi od 15 GB - cita se samo
nekoliko kilobajta sa kraja fajla, ne cijela arhiva.

Jedan crtez se vadi tek kad ga operater izabere, u memoriju, i odmah ide kroz
isti tok kao i da ga je priloziti rukom. Na disk se ne pise nista.

Arhiva u arhivi (zip u zipu): paketi cesto nose jos jedan .zip unutra. Spisak
ulazi i u unutrasnju arhivu (do dubine MAX_DUBINA_UGNIJEZDENJA) i crtez iz nje
imenuje kao 'spoljni.zip!/crtez.svg'. Unutrasnja arhiva se cita u memoriju samo
ako je manja od MAX_UGNIJEZDENA_ARHIVA_BAJTOVA - to cuva od zip-bombe i od toga
da se ne pokusa ucitati vise-gigabajtni unutrasnji zip.

RAR se ne cita: za njega nema nicega u standardnoj biblioteci, a dovlacenje
tudje biblioteke je tacno ono sto smo upravo izbacili zbog licenci.
"""

from __future__ import annotations

import io
import tarfile
import zipfile
from pathlib import Path

from fabagent.core import config as C
from fabagent.core.errors import InvalidParam, OutputError

# Arhive koje umijemo otvoriti, i one koje ne umijemo ali ih treba imenovati.
ZIP_EXT = (".zip",)
# TAR i njegove kompresije cita standardna biblioteka (modul tarfile), pa za
# njih ne treba nijedna tudja biblioteka ni licenca.
TAR_EXT = (".tar", ".tgz", ".tbz", ".tbz2", ".txz")
TAR_SLOZENI = (".tar.gz", ".tar.bz2", ".tar.xz")
# RAR je zatvoren format (RARLAB), a 7z trazi biblioteku pod copyleft licencom.
# Zato se oni ne otvaraju - prepakivanje u .zip je jedini cist put.
NEPODRZANE_ARHIVE = (".rar", ".7z")

# Arhiva u arhivi.
NESTED_SEP = "!/"                                  # spoljni.zip!/crtez.svg
MAX_DUBINA_UGNIJEZDENJA = 3                         # koliko duboko se ulazi (zip u zipu u zipu)
MAX_UGNIJEZDENA_ARHIVA_BAJTOVA = 500 * 1024 * 1024  # unutrasnju arhivu vecu od ovoga ne ucitavamo


def _vrsta(p: Path) -> str:
    """'zip' | 'tar' | '' - po imenu fajla, ne po sadrzaju."""
    ime = p.name.lower()
    if ime.endswith(ZIP_EXT):
        return "zip"
    if ime.endswith(TAR_SLOZENI) or ime.endswith(TAR_EXT) or ime.endswith((".gz", ".bz2", ".xz")):
        return "tar"
    return ""


def _vrsta_ugnijezdene(ime: str) -> str:
    """Vrsta arhive po imenu UNOSA unutar druge arhive. Stroze od _vrsta:
    bare .gz/.bz2/.xz se NE racuna kao tar (moze biti obican gzip jednog fajla)."""
    low = ime.lower()
    if low.endswith(NEPODRZANE_ARHIVE):
        return ""                                   # .rar/.7z unutra se ne diraju
    if low.endswith(ZIP_EXT):
        return "zip"
    if low.endswith(TAR_SLOZENI) or low.endswith(TAR_EXT):
        return "tar"
    return ""


# Najveci pojedinacni crtez koji se vadi iz arhive. Ista granica kao za upload:
# ako nesto ne bi proslo kroz formu, nema razloga da prodje ni ovuda.
MAX_UNOS_BAJTOVA = C.UPLOAD_MAX_BYTES


def _provjeri_putanju(putanja: str | Path) -> Path:
    p = Path(putanja).expanduser()
    if not p.is_absolute():
        raise InvalidParam("putanja: treba puna putanja do fajla, npr. C:\\Users\\...\\paket.zip")
    if not p.exists():
        raise InvalidParam(f"putanja: '{p}' ne postoji")
    return p


def arhive_u_folderu(folder: str | Path, dubina: int = 1) -> list[dict]:
    """Spisak ZIP arhiva u folderu. Vraca ime, punu putanju i velicinu.

    Dubina 1 znaci samo taj folder; 2 i njegove podfoldere, i tako dalje. Bez
    ogranicenja bi pretraga cijelog diska trajala minutama.
    """
    p = Path(folder).expanduser()
    if not p.is_dir():
        raise InvalidParam(f"folder: '{p}' nije folder")
    out = []
    maske = ["*.zip", "*.tar", "*.tgz", "*.tbz", "*.tbz2", "*.txz",
             "*.tar.gz", "*.tar.bz2", "*.tar.xz"]
    vidjeno = set()
    for nivo in range(dubina):
        for maska in maske:
            obrazac = "/".join(["*"] * nivo + [maska]) if nivo else maska
            for f in p.glob(obrazac):
                if str(f) in vidjeno:
                    continue
                vidjeno.add(str(f))
                try:
                    out.append({"ime": f.name, "putanja": str(f), "bajtova": f.stat().st_size})
                except OSError:
                    continue
    out.sort(key=lambda x: x["ime"].lower())
    return out


# --- Citanje iz bilo kog izvora: putanja na disku ILI bajtovi u memoriji ---
# Bajtovi se svaki put obmotaju u novi BytesIO, da vise citanja iz iste
# unutrasnje arhive ne trose isti stream.

def _tar_otvori(src):
    if isinstance(src, (str, Path)):
        return tarfile.open(str(src), "r:*")
    return tarfile.open(fileobj=io.BytesIO(src), mode="r:*")


def _unosi_arhive(src, vrsta) -> list[tuple[str, int, bool]]:
    """(ime, bajtova, je_folder) za svaki unos. src je putanja ili bajtovi."""
    if vrsta == "zip":
        with zipfile.ZipFile(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src) as z:
            return [(i.filename, i.file_size, i.is_dir()) for i in z.infolist()]
    with _tar_otvori(src) as t:
        return [(m.name, m.size, not m.isfile()) for m in t.getmembers()]


def _bajtovi_unosa(src, vrsta, ime: str) -> bytes:
    """Procitaj jedan unos iz arhive (src = putanja ili bajtovi) u memoriju."""
    if vrsta == "zip":
        with zipfile.ZipFile(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src) as z:
            try:
                info = z.getinfo(ime)
            except KeyError:
                raise InvalidParam(f"u arhivi nema fajla '{ime}'") from None
            if info.is_dir():
                raise InvalidParam(f"'{ime}' je folder, ne fajl")
            return z.read(info)
    with _tar_otvori(src) as t:
        try:
            clan = t.getmember(ime)
        except KeyError:
            raise InvalidParam(f"u arhivi nema fajla '{ime}'") from None
        if not clan.isfile():
            raise InvalidParam(f"'{ime}' nije obican fajl")
        tok = t.extractfile(clan)
        if tok is None:
            raise InvalidParam(f"'{ime}' se ne moze procitati iz arhive")
        return tok.read()


def _prikupi(src, vrsta, prefiks: str, dubina: int, unosi: list, stats: dict,
            trazi: str, IMAGE_EXT, SUPPORTED_EXT) -> None:
    """Sakupi crteze iz jedne arhive, ulazeci i u ugnijezdene arhive."""
    for ime_u, velicina, je_folder in _unosi_arhive(src, vrsta):
        if je_folder:
            continue
        nest = _vrsta_ugnijezdene(ime_u)
        if nest and dubina < MAX_DUBINA_UGNIJEZDENJA:
            # Ne ucitavaj ogromnu unutrasnju arhivu u memoriju (zip-bomba / GB zip).
            if velicina and velicina > MAX_UGNIJEZDENA_ARHIVA_BAJTOVA:
                continue
            try:
                podaci = _bajtovi_unosa(src, vrsta, ime_u)
            except (InvalidParam, zipfile.BadZipFile, tarfile.TarError, OSError):
                continue
            try:
                _prikupi(podaci, nest, prefiks + ime_u + NESTED_SEP, dubina + 1,
                         unosi, stats, trazi, IMAGE_EXT, SUPPORTED_EXT)
            except (zipfile.BadZipFile, tarfile.TarError, OSError):
                continue
            continue

        stats["ukupno"] += 1
        ext = Path(ime_u).suffix.lower()
        if ext not in SUPPORTED_EXT:
            continue
        stats["podrzanih"] += 1
        puno_ime = prefiks + ime_u
        if trazi and trazi not in puno_ime.lower():
            continue
        # Paketi za laser nose i produktne fotografije. One se mogu gravirati,
        # ali NISU crtez za rezanje - ako stoje u istom spisku, operater klikne
        # fotografiju i dobije gravuru umjesto dijelova koji se sijeku.
        vrsta_u = "slika" if ext in IMAGE_EXT else "crtez"
        unosi.append({"ime": puno_ime, "bajtova": velicina, "ext": ext, "vrsta": vrsta_u})


def spisak(zip_putanja: str | Path, filter_teksta: str = "") -> dict:
    """Sta je u arhivi. Cita se samo spisak, ne i sadrzaj. Ulazi i u arhive unutar arhive.

    Vraca {"unosi": [...], "ukupno": n, "podrzanih": n, "preskoceno": n}
    gdje je svaki unos {"ime", "bajtova", "ext", "vrsta"}. Crtez iz unutrasnje
    arhive nosi ime oblika 'spoljni.zip!/crtez.svg'.
    """
    from fabagent.core.converter import IMAGE_EXT, SUPPORTED_EXT

    p = _provjeri_putanju(zip_putanja)
    if p.suffix.lower() in NEPODRZANE_ARHIVE:
        raise InvalidParam(f"arhiva: '{p.suffix}' se ne moze otvoriti ovdje - "
                           f"prepakuj je u .zip pa pokusaj ponovo")
    vrsta = _vrsta(p)
    if not vrsta:
        raise InvalidParam(f"arhiva: '{p.suffix}' nije arhiva koju citam "
                           f"(idu .zip, .tar, .tar.gz, .tgz, .tar.bz2, .tar.xz)")

    trazi = (filter_teksta or "").strip().lower()
    unosi: list[dict] = []
    stats = {"ukupno": 0, "podrzanih": 0}
    try:
        _prikupi(p, vrsta, "", 0, unosi, stats, trazi, IMAGE_EXT, SUPPORTED_EXT)
    except (zipfile.BadZipFile, tarfile.TarError) as exc:
        raise InvalidParam(f"arhiva: '{p.name}' je ostecena ili nije arhiva ({exc})") from None
    except OSError as exc:
        raise InvalidParam(f"arhiva: ne mogu otvoriti '{p.name}' ({exc})") from None

    # Crtezi prvi, fotografije na kraj.
    unosi.sort(key=lambda x: (x["vrsta"] != "crtez", x["ime"].lower()))
    crteza = sum(1 for u in unosi if u["vrsta"] == "crtez")
    return {"unosi": unosi, "ukupno": stats["ukupno"], "podrzanih": stats["podrzanih"],
            "crteza": crteza, "slika": len(unosi) - crteza,
            "preskoceno": stats["ukupno"] - stats["podrzanih"], "arhiva": p.name, "putanja": str(p)}


def izvadi(zip_putanja: str | Path, ime: str) -> tuple[str, bytes]:
    """Izvadi jedan crtez iz arhive u memoriju. Vraca (ime fajla, bajtovi).

    Ime se uzima iz spiska same arhive - ne gradi se od onoga sto je stiglo sa
    strane. Tako putanja tipa '../../nesto' ne moze proci, jer takvog imena u
    spisku nema. Ime moze biti i ugnijezdeno ('spoljni.zip!/crtez.svg') - tada se
    prvo izvadi unutrasnja arhiva u memoriju pa iz nje crtez.
    """
    p = _provjeri_putanju(zip_putanja)
    mb = MAX_UNOS_BAJTOVA // (1024 * 1024)
    try:
        src = p
        vrsta = _vrsta(p)
        preostalo = ime
        # Spusti se kroz sve ugnijezdene arhive do zadnje.
        while NESTED_SEP in preostalo:
            vanjski, preostalo = preostalo.split(NESTED_SEP, 1)
            nest = _vrsta_ugnijezdene(vanjski)
            if not nest:
                raise InvalidParam(f"'{vanjski}' nije arhiva koju mogu otvoriti")
            podaci = _bajtovi_unosa(src, vrsta, vanjski)
            if len(podaci) > MAX_UGNIJEZDENA_ARHIVA_BAJTOVA:
                raise InvalidParam(f"unutrasnja arhiva '{vanjski}' je prevelika")
            src, vrsta = podaci, nest

        data = _bajtovi_unosa(src, vrsta, preostalo)
    except (zipfile.BadZipFile, tarfile.TarError) as exc:
        raise InvalidParam(f"arhiva: '{p.name}' je ostecena ({exc})") from None
    except OSError as exc:
        raise OutputError(f"ne mogu procitati iz arhive: {exc}") from None

    if len(data) > MAX_UNOS_BAJTOVA:
        raise InvalidParam(f"'{Path(preostalo).name}' je {len(data) / 1024 / 1024:.1f} MB, "
                           f"a granica je {mb} MB")
    return Path(preostalo).name, data
