"""Arhiva u arhivi (zip u zipu): spisak ulazi unutra, izvadi vadi tacan crtez.

Ne uvozi converter (koristi _prikupi sa poznatim ext skupovima), pa test prolazi
i bez biblioteka za slike. Pokriva bug: paket sa crtezima samo u unutrasnjem zipu
je ranije pokazivao 0 crteza.
"""

import io
import zipfile
from pathlib import Path

from fabagent.core import arhiva as AR

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm"><rect width="10" height="10"/></svg>'
SUPPORTED = {".svg", ".dxf", ".pdf", ".png", ".jpg", ".jpeg"}
IMAGE = {".png", ".jpg", ".jpeg"}


def _napravi_zip_u_zipu(folder: Path) -> Path:
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("art.svg", SVG)
    outer = folder / "outer.zip"
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("top.svg", SVG)
        z.writestr("product.png", b"\x89PNG\r\n\x1a\n" + b"0" * 20)
        z.writestr("folder/pack.zip", inner.getvalue())
    return outer


def _imena(outer: Path) -> list[str]:
    unosi: list[dict] = []
    stats = {"ukupno": 0, "podrzanih": 0}
    AR._prikupi(outer, "zip", "", 0, unosi, stats, "", IMAGE, SUPPORTED)
    return [u["ime"] for u in unosi]


def test_spisak_ulazi_u_unutrasnji_zip(tmp_path):
    outer = _napravi_zip_u_zipu(tmp_path)
    imena = _imena(outer)
    assert "top.svg" in imena
    assert "folder/pack.zip!/art.svg" in imena      # usao u zip-u-zipu


def test_izvadi_iz_unutrasnjeg_zipa(tmp_path):
    outer = _napravi_zip_u_zipu(tmp_path)
    ime, data = AR.izvadi(outer, "folder/pack.zip!/art.svg")
    assert ime == "art.svg"
    assert data == SVG


def test_obican_izvadi_i_dalje_radi(tmp_path):
    outer = _napravi_zip_u_zipu(tmp_path)
    ime, data = AR.izvadi(outer, "top.svg")
    assert ime == "top.svg"
    assert data == SVG


def test_sam_zip_nije_crtez(tmp_path):
    """Unutrasnji .zip se ne pojavljuje kao crtez - samo njegov sadrzaj."""
    outer = _napravi_zip_u_zipu(tmp_path)
    imena = _imena(outer)
    assert "folder/pack.zip" not in imena
