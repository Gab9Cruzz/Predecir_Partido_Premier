"""Conversion de cuotas y metricas, con casos que se pueden calcular a mano."""

from __future__ import annotations

import numpy as np
import pytest

from futbol.modelo.mercado import (
    a_one_hot,
    brier,
    kelly,
    log_loss,
    margen_casa,
    probabilidades_implicitas,
    rps,
    valor_esperado,
)

CUOTAS = (1.50, 4.20, 7.00)


def test_margen_de_la_casa():
    assert margen_casa((2.0, 4.0, 4.0)) == pytest.approx(0.0)
    assert margen_casa(CUOTAS) == pytest.approx(1 / 1.5 + 1 / 4.2 + 1 / 7.0 - 1)


@pytest.mark.parametrize("metodo", ["proporcional", "potencia"])
def test_las_probabilidades_implicitas_suman_uno_y_conservan_el_orden(metodo):
    probs = probabilidades_implicitas(CUOTAS, metodo=metodo)
    assert probs.sum() == pytest.approx(1.0)
    assert probs[0] > probs[1] > probs[2]


@pytest.mark.parametrize("metodo", ["proporcional", "potencia"])
def test_sin_margen_la_probabilidad_es_la_inversa_de_la_cuota(metodo):
    probs = probabilidades_implicitas((2.0, 4.0, 4.0), metodo=metodo)
    np.testing.assert_allclose(probs, [0.5, 0.25, 0.25], atol=1e-9)


def test_el_metodo_potencia_le_quita_mas_margen_al_no_favorito():
    proporcional = probabilidades_implicitas(CUOTAS, metodo="proporcional")
    potencia = probabilidades_implicitas(CUOTAS, metodo="potencia")
    assert potencia[0] > proporcional[0]   # favorito: sube
    assert potencia[2] < proporcional[2]   # no favorito: baja


def test_el_metodo_potencia_tambien_sirve_con_dos_resultados():
    probs = probabilidades_implicitas((1.90, 1.95), metodo="potencia")
    assert probs.sum() == pytest.approx(1.0)
    assert probs[0] > probs[1]


def test_metodo_desconocido():
    with pytest.raises(ValueError):
        probabilidades_implicitas(CUOTAS, metodo="otro")


def test_valor_esperado_y_kelly():
    assert valor_esperado(0.5, 2.0) == pytest.approx(0.0)
    assert valor_esperado(0.5, 2.2) == pytest.approx(0.10)
    # Kelly completo = (p*c - 1) / (c - 1) = 0.10 / 1.2
    assert kelly(0.5, 2.2, fraccion=1.0) == pytest.approx(0.10 / 1.2)
    assert kelly(0.5, 2.2, fraccion=0.25) == pytest.approx(0.25 * 0.10 / 1.2)
    assert kelly(0.4, 2.0) == 0.0     # sin valor no se apuesta
    assert kelly(0.9, 1.0) == 0.0     # cuota sin ganancia


def test_one_hot():
    np.testing.assert_array_equal(
        a_one_hot(["H", "D", "A"]), [[1, 0, 0], [0, 1, 0], [0, 0, 1]])


def test_rps_en_casos_conocidos():
    local, empate, visitante = a_one_hot(["H"]), a_one_hot(["D"]), a_one_hot(["A"])
    seguro_local = np.array([[1.0, 0.0, 0.0]])
    uniforme = np.full((1, 3), 1 / 3)

    assert rps(seguro_local, local) == pytest.approx(0.0)
    # Fallar por dos escalones cuesta el doble que fallar por uno.
    assert rps(seguro_local, visitante) == pytest.approx(1.0)
    assert rps(seguro_local, empate) == pytest.approx(0.5)
    # Uniforme: ((1/3-1)^2 + (2/3-1)^2) / 2 = 5/18 si gana un extremo, 1/9 si hay empate.
    assert rps(uniforme, local) == pytest.approx(5 / 18)
    assert rps(uniforme, visitante) == pytest.approx(5 / 18)
    assert rps(uniforme, empate) == pytest.approx(1 / 9)


def test_brier_y_logloss_en_casos_conocidos():
    local = a_one_hot(["H"])
    uniforme = np.full((1, 3), 1 / 3)
    assert brier(uniforme, local) == pytest.approx(2 / 3)
    assert log_loss(uniforme, local) == pytest.approx(np.log(3))
    assert brier(np.array([[1.0, 0.0, 0.0]]), local) == pytest.approx(0.0)
    assert log_loss(np.array([[0.5, 0.3, 0.2]]), local) == pytest.approx(-np.log(0.5))


def test_las_metricas_promedian_sobre_los_partidos():
    probs = np.array([[1.0, 0.0, 0.0], [1 / 3, 1 / 3, 1 / 3]])
    reales = a_one_hot(["H", "D"])
    assert rps(probs, reales) == pytest.approx((0.0 + 1 / 9) / 2)
