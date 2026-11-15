"""Top de marcadores, distribucion de goles y avisos de discrepancia."""

from __future__ import annotations

import numpy as np
import pytest

from futbol import salida


@pytest.fixture
def matriz() -> np.ndarray:
    m = np.zeros((11, 11))
    m[1, 0], m[1, 1], m[2, 0], m[0, 0], m[3, 2], m[0, 3] = 0.20, 0.15, 0.15, 0.10, 0.10, 0.05
    m[2, 2] = 0.25    # todo suma 1.0
    return m


def test_el_top_3_trae_los_mas_probables_y_su_acumulada(matriz):
    top, acumulada = salida.top_marcadores(matriz, 3)
    assert top[0] == ("2-2", 0.25)
    assert [m for m, _ in top] == ["2-2", "1-0", "1-1"]      # el empate de 0.15 con 2-0 lo gana el orden
    assert acumulada == pytest.approx(sum(p for _, p in top))
    assert salida.top_marcadores(matriz, 1)[1] == pytest.approx(0.25)


def test_la_distribucion_de_goles_totales_suma_uno_y_agrupa_la_cola(matriz):
    dist = salida.distribucion_goles_totales(matriz, hasta=4)
    assert [g for g, _ in dist] == ["0", "1", "2", "3", "4+"]
    assert sum(p for _, p in dist) == pytest.approx(1.0)
    d = dict(dist)
    assert d["0"] == pytest.approx(0.10)             # 0-0
    assert d["1"] == pytest.approx(0.20)             # 1-0
    assert d["2"] == pytest.approx(0.30)             # 1-1 y 2-0
    assert d["3"] == pytest.approx(0.05)             # 0-3
    assert d["4+"] == pytest.approx(0.35)            # 2-2 y 3-2


def test_discrepancia_busca_la_salida_donde_mas_difieren():
    k, dif = salida.discrepancia([0.50, 0.25, 0.25], [0.38, 0.27, 0.35])
    assert (k, round(dif, 2)) == (0, 0.12)
    k, dif = salida.discrepancia([0.30, 0.25, 0.45], [0.38, 0.27, 0.35])
    assert (k, round(dif, 2)) == (2, 0.10)


ETIQUETAS = ("Gana A", "Empate", "Gana B")


def test_no_hay_aviso_si_coinciden_o_difieren_poco():
    assert salida.aviso_discrepancia([0.45, 0.28, 0.27], [0.43, 0.29, 0.28], ETIQUETAS) is None
    assert salida.aviso_discrepancia([0.45, 0.28, 0.27], [0.36, 0.30, 0.34], ETIQUETAS) is None


def test_aviso_normal_y_aviso_fuerte():
    normal = salida.aviso_discrepancia([0.50, 0.28, 0.22], [0.38, 0.30, 0.32], ETIQUETAS)
    assert normal.startswith("Discrepancia:") and "Gana A" in normal and "+12 puntos" in normal
    assert "FUERTE" not in normal
    fuerte = salida.aviso_discrepancia([0.30, 0.25, 0.45], [0.55, 0.25, 0.20], ETIQUETAS)
    assert fuerte.startswith("DISCREPANCIA FUERTE") and "-25 puntos" in fuerte
    assert "mercado" in fuerte


def test_los_umbrales_estan_ordenados():
    assert 0 < salida.UMBRAL_DISCREPANCIA < salida.UMBRAL_DISCREPANCIA_FUERTE < 1
