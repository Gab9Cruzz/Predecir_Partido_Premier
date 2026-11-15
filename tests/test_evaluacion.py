"""El protocolo de evaluacion: metricas, calibracion e intervalos."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from futbol import evaluacion
from futbol.modelo.mercado import a_one_hot, brier, log_loss, rps


def _fila(k: int, probs, goles, mercado=None, temporada="2020/2021") -> dict:
    fila = {c: None for c in evaluacion.COLUMNAS_DETALLE}
    fila.update(
        fecha=date(2020, 9, 1 + k % 28), temporada=temporada,
        local=f"L{k}", visitante=f"V{k}", goles_local=goles[0], goles_visitante=goles[1],
        datos_hasta="2020-08-31", xg_local=1.5, xg_visitante=1.1,
        p_local=float(probs[0]), p_empate=float(probs[1]), p_visitante=float(probs[2]),
        p_mas_15=0.75, p_mas_25=0.5, p_mas_35=0.3, p_ambos_marcan=0.5,
        p_local_menos_15=0.2, marcador_top="1-1",
    )
    if mercado is not None:
        fila.update(m_local=float(mercado[0]), m_empate=float(mercado[1]),
                    m_visitante=float(mercado[2]),
                    m_mas_25=0.52)
    return fila


def _detalle(n: int = 200, semilla: int = 1, sesgo: float = 0.0) -> list[dict]:
    rng = np.random.default_rng(semilla)
    filas = []
    for k in range(n):
        p = rng.dirichlet([4, 2.5, 3])
        goles = [(2, 0), (1, 1), (0, 1)][rng.choice(3, p=p)]
        ruidosa = np.clip(p + sesgo * np.array([1, 0, -1]), 0.01, None)
        filas.append(_fila(k, ruidosa / ruidosa.sum(), goles, mercado=p))
    return filas


def test_las_metricas_por_partido_promedian_a_las_de_mercado_py():
    probs = np.array([[0.5, 0.3, 0.2], [0.2, 0.3, 0.5], [0.1, 0.2, 0.7]])
    reales = a_one_hot(["H", "D", "A"])
    assert evaluacion.rps_por_partido(probs, reales).mean() == pytest.approx(rps(probs, reales))
    assert evaluacion.brier_por_partido(probs, reales).mean() == pytest.approx(brier(probs, reales))
    assert evaluacion.logloss_por_partido(probs, reales).mean() == pytest.approx(
        log_loss(probs, reales))


def test_ece_cero_si_la_frecuencia_coincide_con_lo_predicho():
    p = np.array([0.25] * 4 + [0.75] * 4)
    y = np.array([1, 0, 0, 0, 1, 1, 1, 0])
    assert evaluacion.ece(p, y) == pytest.approx(0.0)


def test_ece_en_un_caso_calculado_a_mano():
    # Se predice 0.8 y pasa la mitad de las veces: error 0.3 en el unico tramo.
    assert evaluacion.ece(np.full(10, 0.8), np.array([1, 0] * 5)) == pytest.approx(0.3)


def test_tabla_de_calibracion_omite_tramos_con_pocos_casos():
    p = np.array([0.15] * 30 + [0.95] * 3)
    y = np.array([0] * 27 + [1] * 3 + [1] * 3)
    tabla = evaluacion.tabla_calibracion(p, y)
    assert [t["rango"] for t in tabla] == ["10%-20%"]
    assert tabla[0]["n"] == 30
    assert tabla[0]["observado"] == pytest.approx(0.1)
    # La probabilidad 1.0 cae en el ultimo tramo, no fuera de la tabla.
    assert evaluacion.tabla_calibracion(np.ones(25), np.ones(25))[0]["rango"] == "90%-100%"


def test_el_bootstrap_es_reproducible_y_encierra_a_la_media():
    valores = np.random.default_rng(0).normal(0.01, 0.2, 500)
    media, lo, hi = evaluacion.ic_bootstrap(valores)
    assert (media, lo, hi) == evaluacion.ic_bootstrap(valores)
    assert lo < media < hi
    assert media == pytest.approx(valores.mean())
    # Con 500 datos y desvio 0.2 el error estandar ronda 0.009.
    assert 0.02 < hi - lo < 0.05


def test_el_bootstrap_de_una_constante_no_tiene_ancho():
    assert evaluacion.ic_bootstrap(np.full(50, 0.3)) == pytest.approx((0.3, 0.3, 0.3))


def test_comparar_una_corrida_consigo_misma_da_cero():
    detalle = _detalle()
    c = evaluacion.comparar(detalle, detalle)
    assert c["n"] == len(detalle)
    assert c["RPS"] == pytest.approx((0.0, 0.0, 0.0))


def test_comparar_detecta_un_modelo_claramente_peor():
    bueno, sesgado = _detalle(n=600), _detalle(n=600, sesgo=0.25)
    media, lo, _ = evaluacion.comparar(sesgado, bueno)["RPS"]
    assert media > 0 and lo > 0
    assert "EMPEORA" in evaluacion.informe(sesgado, base=bueno)
    assert "MEJORA" in evaluacion.informe(bueno, base=sesgado)


def test_comparar_solo_usa_los_partidos_comunes():
    detalle = _detalle(n=100)
    c = evaluacion.comparar(detalle[:80], detalle[20:])
    assert (c["n"], c["solo_en_nueva"], c["solo_en_base"]) == (60, 20, 20)
    with pytest.raises(ValueError):
        evaluacion.comparar(detalle[:10], detalle[50:])


def test_resumir_compara_con_el_mercado_sobre_los_mismos_partidos():
    detalle = _detalle(n=300)
    for fila in detalle[:100]:     # un tercio sin cuotas
        fila.update(m_local=None, m_empate=None, m_visitante=None, m_mas_25=None)
    r = evaluacion.resumir(detalle)
    assert r["n"] == 300
    assert r["mercados"]["mercado"]["n"] == 200
    assert "cierre" not in r["mercados"]          # ninguna fila trae cuotas de cierre
    assert r["azar"]["LogLoss"] == pytest.approx(np.log(3))
    assert r["calibracion"]["+2.5 goles"]["mercado"]["n"] == 200
    assert "Informe" in evaluacion.informe(detalle, titulo="Informe")


def test_guardar_y_cargar_el_detalle_no_pierde_nada(tmp_path):
    detalle = _detalle(n=40)
    detalle[0].update(m_local=None, m_empate=None, m_visitante=None, m_mas_25=None)
    ruta = tmp_path / "sub" / "detalle.csv"
    evaluacion.guardar_detalle(detalle, ruta)
    assert evaluacion.cargar_detalle(ruta) == detalle


def test_reparto_de_temporadas_del_protocolo():
    disponibles = {"2021/2022", "2022/2023", "2023/2024", "2025/2026", "2026/2027"}
    assert evaluacion.temporadas_del_protocolo("dev", disponibles) == {"2021/2022", "2022/2023"}
    assert evaluacion.temporadas_del_protocolo("holdout", disponibles) == {
        "2023/2024", "2025/2026"}
    # La temporada en curso no entra en ninguno de los dos.
    assert "2026/2027" not in (evaluacion.temporadas_del_protocolo("dev", disponibles)
                               | evaluacion.temporadas_del_protocolo("holdout", disponibles))
    with pytest.raises(ValueError):
        evaluacion.temporadas_del_protocolo("todo", disponibles)
