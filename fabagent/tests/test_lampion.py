"""Lampion: generira se kroz isti tok kao ostali sabloni, sa SCORE linijama i bez kolizija."""
import pytest

from fabagent.core import config as C
from fabagent.core.errors import InvalidGeometry, InvalidParam
from fabagent.laser import svg_builder
from fabagent.laser.svg_validator import parse_path_d_open

EX = C.LASER_TEMPLATES["lampion"].example


def test_primjer_prolazi_i_ima_pet_dijelova_na_vise_ploca():
    res = svg_builder.build("lampion", EX)
    sheets = res.all_sheets()
    assert len(sheets) >= 2
    svg = "".join(s for _, s in sheets)
    for ime in ("prsten_zadnji", "prsten_middle", "prsten_prednji", "baza", "kruna"):
        assert ime in svg


def test_score_ima_otvorene_linije_u_svgu():
    res = svg_builder.build("lampion", EX)
    otvorene = 0
    import xml.etree.ElementTree as ET
    for _, svg in res.all_sheets():
        for g in ET.fromstring(svg):
            if g.get("id") == "SCORE":
                for p in g:
                    otvorene += len(parse_path_d_open(p.get("d"))[1])
    assert otvorene > 50


def test_pogresna_debljina_se_odbija():
    with pytest.raises((InvalidParam, InvalidGeometry)):
        svg_builder.build("lampion", dict(EX, debljina_mm=4))


@pytest.mark.parametrize("d", [150, 250, 300])
def test_drugi_promjeri(d):
    svg_builder.build("lampion", dict(EX, promjer_mm=d))
