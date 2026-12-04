"""Radni ekran: sivi tonovi sa minimalnom snagom (kao Min Power slike u LightBurn-u)."""

import base64

import numpy as np
import pytest

from fabagent.core import workspace as W
from fabagent.core.errors import OutOfRange

cv2 = pytest.importorskip("cv2")


def trake():
    """Slika od tri vodoravne trake: crno, srednje sivo (128), bijelo."""
    img = np.full((60, 60), 255, np.uint8)
    img[:20] = 0
    img[20:40] = 128
    return "data:image/png;base64," + base64.b64encode(cv2.imencode(".png", img)[1].tobytes()).decode()


def mapa(**dodatno):
    im = {"layer": 0, "corners": [[0, 0], [30, 0], [30, 30], [0, 30]], "data": trake(), "mode": "grayscale"}
    im.update(dodatno)
    return W.image_power_map(W.parse_images([im])[0], 0.5)[0]       # 60 x 60 tacaka, trake po 20


def test_bez_minimuma_snaga_prati_tamu():
    p = mapa()
    assert p[10].mean() == pytest.approx(1.0, abs=0.01)
    assert p[30].mean() == pytest.approx(1.0 - 128 / 255, abs=0.02)
    assert p[50].mean() == 0.0


def test_minimalna_snaga_podize_sive_tonove_a_bijelo_ostaje_nula():
    p = mapa(power_min_pct=40)
    tama = 1.0 - 128 / 255
    assert p[10].mean() == pytest.approx(1.0, abs=0.01)             # crno ostaje punom snagom
    assert p[30].mean() == pytest.approx(0.4 + 0.6 * tama, abs=0.02)
    assert p[50].mean() == 0.0                                      # cisto bijelo se nikad ne pali


def test_minimalna_snaga_van_opsega_se_odbija_a_za_druge_rezime_ignorise():
    with pytest.raises(OutOfRange):
        mapa(power_min_pct=150)
    p = mapa(mode="threshold", threshold=100, power_min_pct=40)
    assert set(np.unique(p)) <= {0.0, 1.0}
