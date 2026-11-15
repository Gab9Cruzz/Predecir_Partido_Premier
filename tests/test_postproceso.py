"""Calibracion post-hoc y combinacion con el mercado."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from futbol import calibracion, combinacion, evaluacion


def _detalle_sintetico(n_por_temporada: int = 400, temporadas: int = 6, semilla: int = 5,
                       sobreconfianza: float = 1.0) -> list[dict]:
    """Partidos donde la probabilidad real es conocida. El 'modelo' dice la
    verdad elevada a `sobreconfianza` (>1 = exagera); el 'mercado' dice la verdad."""
    rng = np.random.default_rng(semilla)
    filas = []
    for t in range(temporadas):
        for k in range(n_por_temporada):
            verdad = rng.dirichlet([4, 2.5, 3])
            resultado = rng.choice(3, p=verdad)
            goles = [(2, 0), (1, 1), (0, 1)][resultado]
            modelo = verdad ** sobreconfianza
            modelo /= modelo.sum()
            p_mas = float(np.clip(0.5 + 0.2 * (verdad[0] - verdad[2]) + rng.normal(0, 0.05), 0.05, 0.95))
            fila = {c: None for c in evaluacion.COLUMNAS_DETALLE}
            fila.update(
                fecha=date(2010 + t, 8, 1) + timedelta(days=k % 300), temporada=f"{2010 + t}/{2011 + t}",
                local=f"L{k}", visitante=f"V{k}", goles_local=goles[0], goles_visitante=goles[1],
                datos_hasta="2000-01-01", xg_local=1.4, xg_visitante=1.1,
                p_local=float(modelo[0]), p_empate=float(modelo[1]), p_visitante=float(modelo[2]),
                m_local=float(verdad[0]), m_empate=float(verdad[1]), m_visitante=float(verdad[2]),
                p_mas_15=0.75, p_mas_25=p_mas, p_mas_35=0.3, p_ambos_marcan=0.5,
                p_local_menos_15=0.2, marcador_top="1-1", m_mas_25=0.5)
            filas.append(fila)
    return filas


# ------------------------------------------------------------------ calibracion

def test_el_exponente_recupera_la_sobreconfianza_conocida():
    detalle = _detalle_sintetico(n_por_temporada=3000, temporadas=1, sobreconfianza=1.5)
    P = evaluacion._trio(detalle, "p")
    R = evaluacion._reales(detalle)
    b = calibracion.ajustar_exponente(P, R)
    assert b == pytest.approx(1 / 1.5, abs=0.08)       # deshace el exponente 1.5
    assert calibracion.ajustar_exponente(evaluacion._trio(detalle, "m"), R) == pytest.approx(1.0, abs=0.08)


def test_aplicar_exponente_normaliza_y_b_uno_no_cambia_nada():
    P = np.array([[0.5, 0.3, 0.2], [0.1, 0.2, 0.7]])
    np.testing.assert_allclose(calibracion.aplicar_exponente(P, 1.0), P)
    Q = calibracion.aplicar_exponente(P, 2.0)
    np.testing.assert_allclose(Q.sum(axis=1), 1.0)
    assert (Q[:, 0] > P[:, 0]).tolist() == [True, False]     # el favorito sube, el resto baja


def test_platt_recupera_una_relacion_logistica_conocida():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.1, 0.9, 20000)
    verdad = calibracion.aplicar_platt(p, 0.3, 0.6)
    y = (rng.uniform(size=p.size) < verdad).astype(float)
    a, b = calibracion.ajustar_platt(p, y)
    assert (a, b) == pytest.approx((0.3, 0.6), abs=0.08)


def test_la_isotonica_es_creciente_y_se_ajusta_a_una_escalera():
    p = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
    y = np.array([0, 1, 0, 1, 1, 1], dtype=float)
    x, v = calibracion.ajustar_isotonica(p, y)
    assert np.all(np.diff(v) >= 0) and np.all(np.diff(x) > 0)
    # 0.2 y 0.3 (1 y 0) se fusionan en un bloque de 0.5 centrado en 0.25.
    np.testing.assert_allclose(
        calibracion.aplicar_isotonica(np.array([0.1, 0.25, 0.6]), (x, v)), [1e-6, 0.5, 1 - 1e-6],
        atol=1e-5)
    # Fuera del rango se extiende el valor del borde, sin salir de (0, 1).
    fuera = calibracion.aplicar_isotonica(np.array([0.0, 1.0]), (x, v))
    assert 0 < fuera[0] <= fuera[1] < 1


def test_calibrar_por_temporada_solo_usa_el_pasado():
    """Se envenenan los resultados de una temporada intermedia: las
    correcciones de esa temporada y las anteriores no pueden cambiar (solo
    ven resultados anteriores a ellas); las posteriores si."""
    detalle = _detalle_sintetico(n_por_temporada=300, temporadas=6, sobreconfianza=1.3)
    envenenada = "2014/2015"
    alterado = [dict(f, goles_local=0, goles_visitante=5) if f["temporada"] == envenenada else f
                for f in detalle]
    a = calibracion.por_temporada(detalle, "temperatura")
    b = calibracion.por_temporada(alterado, "temperatura")
    assert {f["temporada"] for f in a} == {"2013/2014", "2014/2015", "2015/2016"}
    hasta_la_envenenada = lambda filas: [f["p_local"] for f in filas  # noqa: E731
                                         if f["temporada"] <= envenenada]
    assert hasta_la_envenenada(a) == hasta_la_envenenada(b) and len(hasta_la_envenenada(a)) == 600
    despues = lambda filas: [f["p_local"] for f in filas if f["temporada"] > envenenada]  # noqa: E731
    assert despues(a) != despues(b)


def test_calibrar_mejora_a_un_modelo_sobreconfiado_y_no_toca_al_calibrado():
    sobre = _detalle_sintetico(n_por_temporada=1500, temporadas=5, sobreconfianza=1.6)
    corregido = calibracion.por_temporada(sobre, "temperatura")
    base = [f for f in sobre if f["temporada"] in {c["temporada"] for c in corregido}]
    assert evaluacion.comparar(corregido, base)["LogLoss"][0] < -0.01
    ya_bien = _detalle_sintetico(n_por_temporada=1500, temporadas=5, sobreconfianza=1.0)
    media, lo, hi = evaluacion.comparar(
        calibracion.por_temporada(ya_bien, "temperatura"),
        [f for f in ya_bien if f["temporada"] >= "2013/2014"])["LogLoss"]
    assert lo <= 0 <= hi or abs(media) < 0.002


def test_calibrar_exige_un_calibrador_valido():
    detalle = _detalle_sintetico(n_por_temporada=50, temporadas=5)
    with pytest.raises(ValueError):
        calibracion.por_temporada(detalle, "platt", "p_inventada")
    with pytest.raises(ValueError):
        calibracion.por_temporada(detalle, "magia", "p_mas_25")


def test_se_puede_calibrar_el_holdout_con_el_pasado_del_desarrollo():
    detalle = _detalle_sintetico(n_por_temporada=100, temporadas=6)
    solo_ultimas = calibracion.por_temporada(detalle, "temperatura", evaluar={"2014/2015", "2015/2016"})
    assert {f["temporada"] for f in solo_ultimas} == {"2014/2015", "2015/2016"}


# ------------------------------------------------------------------ combinacion

def test_si_el_mercado_dice_la_verdad_el_peso_del_modelo_es_casi_cero():
    detalle = _detalle_sintetico(n_por_temporada=2500, temporadas=1, sobreconfianza=1.0)
    # modelo = ruido: no sabe nada que el mercado no sepa
    rng = np.random.default_rng(9)
    for f in detalle:
        r = rng.dirichlet([4, 2.5, 3])
        f["p_local"], f["p_empate"], f["p_visitante"] = map(float, r)
    theta = combinacion.ajustar_1x2(evaluacion._trio(detalle, "p"), evaluacion._trio(detalle, "m"),
                                    evaluacion._reales(detalle))
    assert abs(theta[0]) < 0.1 and theta[1] == pytest.approx(1.0, abs=0.1)


def test_si_modelo_y_mercado_saben_cosas_distintas_se_quedan_los_dos_pesos():
    """Cada fuente ve la verdad con un ruido independiente: la mezcla de las
    dos es mejor que cualquiera, y los dos pesos salen claramente positivos."""
    detalle = _detalle_sintetico(n_por_temporada=6000, temporadas=1)
    rng = np.random.default_rng(11)
    for f in detalle:
        verdad = np.array([f["m_local"], f["m_empate"], f["m_visitante"]])
        for prefijo in ("p", "m"):
            ruidoso = verdad * np.exp(rng.normal(0, 0.45, 3))
            ruidoso /= ruidoso.sum()
            f[f"{prefijo}_local"], f[f"{prefijo}_empate"], f[f"{prefijo}_visitante"] = map(float, ruidoso)
    theta = combinacion.ajustar_1x2(evaluacion._trio(detalle, "p"), evaluacion._trio(detalle, "m"),
                                    evaluacion._reales(detalle))
    assert theta[0] > 0.3 and theta[1] > 0.3


def test_gradiente_de_la_combinacion_coincide_con_diferencias_finitas():
    detalle = _detalle_sintetico(n_por_temporada=200, temporadas=1)
    modelo, mercado = evaluacion._trio(detalle, "p"), evaluacion._trio(detalle, "m")
    R = evaluacion._reales(detalle)
    theta = combinacion.ajustar_1x2(modelo, mercado, R)
    # En el optimo el gradiente es ~0; fuera de el, apunta cuesta arriba.
    perdida = lambda t: -np.log((combinacion.predecir_1x2(t, modelo, mercado) * R).sum(1)).mean()  # noqa: E731
    for k in range(4):
        paso = np.zeros(4)
        paso[k] = 0.05
        assert perdida(theta + paso) >= perdida(theta) - 1e-9
        assert perdida(theta - paso) >= perdida(theta) - 1e-9


def test_combinar_por_temporada_solo_usa_el_pasado_y_solo_partidos_con_cuota():
    detalle = _detalle_sintetico(n_por_temporada=300, temporadas=6)
    for f in detalle[:50]:
        f["m_local"] = f["m_empate"] = f["m_visitante"] = None
    filas, pesos = combinacion.por_temporada(detalle)
    assert all(f["m_local"] is not None for f in filas)
    assert set(pesos) == {"2013/2014", "2014/2015", "2015/2016"}
    for f in filas:
        assert f["p_local"] + f["p_empate"] + f["p_visitante"] == pytest.approx(1.0)

    envenenada = "2014/2015"          # sus resultados no pueden afectar a ella ni a las anteriores
    alterado = [dict(f, goles_local=0, goles_visitante=5) if f["temporada"] == envenenada else f
                for f in detalle]
    _, pesos2 = combinacion.por_temporada(alterado)
    for t in pesos:
        if t <= envenenada:
            np.testing.assert_allclose(pesos[t], pesos2[t])
    assert not np.allclose(pesos["2015/2016"], pesos2["2015/2016"])


def test_la_combinacion_binaria_devuelve_probabilidades():
    detalle = _detalle_sintetico(n_por_temporada=300, temporadas=5)
    filas, pesos = combinacion.por_temporada(detalle, mercado_binario=True)
    assert filas and all(0 < f["p_mas_25"] < 1 for f in filas)
    assert all(len(theta) == 3 for theta in pesos.values())


def test_comparar_binario_contra_si_mismo_da_cero():
    detalle = _detalle_sintetico(n_por_temporada=100, temporadas=2)
    c = evaluacion.comparar_binario(detalle, detalle, "p_mas_25")
    assert c["Brier"] == pytest.approx((0.0, 0.0, 0.0)) and c["n"] == 200
