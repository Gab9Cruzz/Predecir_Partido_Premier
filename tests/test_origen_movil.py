"""Protocolo de origen movil: ninguna temporada se elige con datos propios o futuros."""

from __future__ import annotations

import copy
from datetime import date

import pytest

import origen_movil
from futbol import evaluacion
from futbol.backtest import seleccion_origen_movil

TEMPORADAS = ["2014/2015", "2015/2016", "2016/2017", "2017/2018", "2018/2019"]


def _filas(p_local_por_temporada: dict[str, float], n: int = 20) -> list[dict]:
    """Detalle sintetico: todos los partidos los gana el local, asi que cuanto
    mas alta la probabilidad local, mejor el RPS."""
    filas = []
    for i, temporada in enumerate(TEMPORADAS):
        p = p_local_por_temporada[temporada]
        for k in range(n):
            fila = {c: None for c in evaluacion.COLUMNAS_DETALLE}
            fila.update(fecha=date(2014 + i, 9, 1 + k), temporada=temporada,
                        local=f"L{k}", visitante=f"V{k}", goles_local=2, goles_visitante=0,
                        p_local=p, p_empate=(1 - p) / 2, p_visitante=(1 - p) / 2)
            filas.append(fila)
    return filas


@pytest.fixture
def detalles():
    """A es estable (0.5). B es algo peor antes de 2017/18 y mucho mejor
    desde 2017/18 en adelante."""
    a = _filas({t: 0.5 for t in TEMPORADAS})
    b = _filas({"2014/2015": 0.45, "2015/2016": 0.45, "2016/2017": 0.45,
                "2017/2018": 0.95, "2018/2019": 0.95})
    return {"A": a, "B": b}


def test_ninguna_temporada_se_elige_con_datos_propios_o_posteriores(detalles):
    cosido, elegidos = seleccion_origen_movil(detalles, ["2017/2018", "2018/2019"], "2014/2015")
    # Para 2017/18 solo cuenta el pasado, donde A es mejor: B no puede ganar por
    # ser mejor justo en 2017/18.
    assert elegidos["2017/2018"] == "A"
    # Para 2018/19 ya cuenta 2017/18, donde B fue mucho mejor.
    assert elegidos["2018/2019"] == "B"
    assert [f["p_local"] for f in cosido if f["temporada"] == "2017/2018"] == [0.5] * 20
    assert [f["p_local"] for f in cosido if f["temporada"] == "2018/2019"] == [0.95] * 20


def test_cambiar_el_futuro_no_cambia_la_eleccion_del_pasado(detalles):
    objetivo = ["2016/2017", "2017/2018"]
    _, antes = seleccion_origen_movil(detalles, objetivo, "2014/2015")
    alterados = copy.deepcopy(detalles)
    for fila in alterados["A"]:
        if fila["temporada"] >= "2017/2018":       # A desastroso de 2017/18 en adelante
            fila.update(p_local=0.01, p_empate=0.01, p_visitante=0.98)
    for fila in alterados["B"]:
        if fila["temporada"] >= "2017/2018":
            fila.update(p_local=0.99, p_empate=0.005, p_visitante=0.005)
    _, despues = seleccion_origen_movil(alterados, objetivo, "2014/2015")
    assert despues == antes == {"2016/2017": "A", "2017/2018": "A"}


def test_con_un_solo_candidato_el_cosido_es_ese_candidato(detalles):
    solo = {"A": detalles["A"]}
    cosido, elegidos = seleccion_origen_movil(solo, ["2016/2017", "2018/2019"], "2014/2015")
    assert elegidos == {"2016/2017": "A", "2018/2019": "A"}
    assert cosido == [f for f in detalles["A"] if f["temporada"] in ("2016/2017", "2018/2019")]


def test_empate_gana_el_primero_y_sin_pasado_falla(detalles):
    iguales = {"actual": detalles["A"], "otro": copy.deepcopy(detalles["A"])}
    _, elegidos = seleccion_origen_movil(iguales, ["2016/2017"], "2014/2015")
    assert elegidos == {"2016/2017": "actual"}
    with pytest.raises(ValueError):
        seleccion_origen_movil(detalles, ["2014/2015"], "2014/2015")


def test_solo_cuentan_los_partidos_comunes(detalles):
    # Si B no tiene un partido, ese partido no cuenta para nadie.
    recortado = dict(detalles, B=[f for f in detalles["B"] if f["local"] != "L0"])
    cosido, _ = seleccion_origen_movil(recortado, ["2016/2017"], "2014/2015")
    assert len(cosido) == 19 and all(f["local"] != "L0" for f in cosido)


def test_la_temporada_en_curso_nunca_se_puntua():
    disponibles = {f"{a}/{a + 1}" for a in range(2001, 2028)}
    for protocolo in ("dev", "holdout", "origen-movil"):
        puntuadas = evaluacion.temporadas_del_protocolo(protocolo, disponibles)
        assert puntuadas and max(puntuadas) <= "2025/2026"
        assert "2026/2027" not in puntuadas and "2027/2028" not in puntuadas
    assert "2026/2027" not in evaluacion.TEMPORADAS_ORIGEN_MOVIL
    origen = evaluacion.temporadas_del_protocolo("origen-movil", disponibles)
    assert min(origen) == "2002/2003" and "2001/2002" not in origen
    assert set(evaluacion.TEMPORADAS_ORIGEN_MOVIL) <= origen


def test_parsear_candidato():
    assert origen_movil.parsear_candidato("actual:") == ("actual", {})
    assert origen_movil.parsear_candidato("a:xi_nivel=0.008,regularizacion_nivel=10") == (
        "a", {"xi_nivel": 0.008, "regularizacion_nivel": 10})
    assert origen_movil.parsear_candidato("b:x=None, y=True") == ("b", {"x": None, "y": True})
    for malo in ("sin_dos_puntos", ":x=1", "a:x"):
        with pytest.raises(ValueError):
            origen_movil.parsear_candidato(malo)
