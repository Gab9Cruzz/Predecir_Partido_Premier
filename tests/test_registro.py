"""Registro automatico de predicciones: reglas de auditoria y evaluacion."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

import pytest
from conftest import crear_partido

import ingesta
from futbol import evaluacion, registro
from futbol.modelo.dixon_coles import DixonColes
from init_db import DDL_SCHEMA

HOY = datetime(2026, 11, 20, 10, 30)


@pytest.fixture
def conn():
    conexion = sqlite3.connect(":memory:")
    conexion.executescript(DDL_SCHEMA)
    registro.asegurar_tabla(conexion)
    yield conexion
    conexion.close()


@pytest.fixture(scope="module")
def modelo(partidos_sinteticos):
    return DixonColes().ajustar(partidos_sinteticos)


def _partido_en_base(conn, fecha, local="Sup0", visitante="Sup1", goles=(None, None), **extra):
    """Crea el partido en la base (como lo dejaria la ingesta) y lo devuelve como Partido."""
    cursor = conn.cursor()
    ingesta.guardar_partido(cursor, fecha.isoformat(), local, visitante, "2026/2027", "E0",
                            {"FTHG": goles[0], "FTAG": goles[1]})
    return crear_partido(fecha, local, visitante, *goles, temporada="2026/2027", **extra)


CUOTAS = dict(cuota_local=2.0, cuota_empate=3.5, cuota_visitante=4.0,
              cuota_mas_25=1.9, cuota_menos_25=1.95)


def test_registra_el_modelo_y_el_mercado_del_momento(conn, modelo):
    partido = _partido_en_base(conn, date(2026, 11, 28), **CUOTAS)
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    assert registro.registrar(conn, partido, pred, "v1", "mercado", ahora=HOY) == "registrada"

    fila = conn.execute("SELECT * FROM predicciones").fetchone()
    columnas = [d[0] for d in conn.execute("SELECT * FROM predicciones").description]
    f = dict(zip(columnas, fila))
    assert f["fecha_prediccion"] == "2026-11-20T10:30:00"
    assert f["version_modelo"] == "v1" and f["fuente_mostrada"] == "mercado"
    assert f["p_local"] == pytest.approx(pred.prob_local)
    assert f["lambda_local"] == pytest.approx(pred.goles_esperados_local)
    assert f["p_mas_25"] == pytest.approx(pred.prob_mas_de(2.5))
    # Se guardan las cuotas del momento Y sus probabilidades implicitas.
    assert (f["cuota_local"], f["cuota_empate"], f["cuota_visitante"]) == (2.0, 3.5, 4.0)
    assert f["m_local"] + f["m_empate"] + f["m_visitante"] == pytest.approx(1.0)
    assert f["m_local"] > f["m_empate"] > 0


def test_una_prediccion_registrada_no_se_sobrescribe(conn, modelo):
    partido = _partido_en_base(conn, date(2026, 11, 28), **CUOTAS)
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    registro.registrar(conn, partido, pred, "v1", "modelo", ahora=HOY)

    otra = modelo.predecir("Sup3", "Sup1", liga="E0", estricto=True)     # otra prediccion
    mas_tarde = datetime(2026, 11, 27, 9, 0)
    assert registro.registrar(conn, partido, otra, "v1", "modelo", ahora=mas_tarde) == "ya_existia"
    f = conn.execute("SELECT fecha_prediccion, p_local FROM predicciones").fetchall()
    assert f == [("2026-11-20T10:30:00", pytest.approx(pred.prob_local))]
    # Otra version del modelo si puede predecir el mismo partido.
    assert registro.registrar(conn, partido, otra, "v2", "modelo", ahora=mas_tarde) == "registrada"
    assert conn.execute("SELECT COUNT(*) FROM predicciones").fetchone()[0] == 2


def test_no_se_registran_partidos_jugados_ni_de_fecha_pasada(conn, modelo):
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    jugado = _partido_en_base(conn, date(2026, 11, 14), goles=(2, 1))
    assert registro.registrar(conn, jugado, pred, "v1", "modelo", ahora=HOY) == "ya_jugado"
    # Sin resultado cargado pero con fecha anterior a hoy: ya se jugo, seria hacer trampa.
    atrasado = _partido_en_base(conn, date(2026, 11, 19), "Sup2", "Sup3")
    assert registro.registrar(conn, atrasado, pred, "v1", "modelo", ahora=HOY) == "fecha_pasada"
    # El mismo dia si: todavia no se sabe el resultado.
    hoy = _partido_en_base(conn, date(2026, 11, 20), "Sup4", "Sup5")
    assert registro.registrar(conn, hoy, pred, "v1", "modelo", ahora=HOY) == "registrada"
    ausente = crear_partido(date(2026, 12, 1), "Sup0", "Sup2", None, None, temporada="2026/2027")
    assert registro.registrar(conn, ausente, pred, "v1", "modelo", ahora=HOY) == "sin_partido"


def test_sin_cuotas_se_registra_igual_con_el_mercado_vacio(conn, modelo):
    partido = _partido_en_base(conn, date(2026, 11, 28))
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    registro.registrar(conn, partido, pred, "v1", "modelo", ahora=HOY)
    assert conn.execute("SELECT cuota_local, m_local FROM predicciones").fetchone() == (None, None)


def test_evaluar_solo_ve_partidos_con_resultado_y_agrupa_por_version(conn, modelo):
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    p1 = _partido_en_base(conn, date(2026, 11, 28), **CUOTAS)
    p2 = _partido_en_base(conn, date(2026, 11, 29), "Sup2", "Sup3", **CUOTAS)
    for partido in (p1, p2):
        registro.registrar(conn, partido, pred, "v1", "mercado", ahora=HOY)
    registro.registrar(conn, p1, pred, "v2", "modelo", ahora=HOY)
    assert registro.detalle_por_version(conn) == {}      # nadie jugo todavia

    ingesta.guardar_partido(conn.cursor(), "2026-11-28", "Sup0", "Sup1", "2026/2027", "E0",
                            {"FTHG": 3, "FTAG": 0})
    por_version = registro.detalle_por_version(conn)
    assert {v: len(d) for v, d in por_version.items()} == {"v1": 1, "v2": 1}

    fila = por_version["v1"][0]
    assert (fila["local"], fila["goles_local"], fila["goles_visitante"]) == ("Sup0", 3, 0)
    assert fila["fecha"] == date(2026, 11, 28) and not fila["cuotas_de_base"]
    assert fila["m_local"] + fila["m_empate"] + fila["m_visitante"] == pytest.approx(1.0)
    assert 0 < fila["m_mas_25"] < 1
    assert registro.detalle_por_version(conn, "v2").keys() == {"v2"}
    # El detalle es compatible con el protocolo de evaluacion.
    assert evaluacion.resumir(por_version["v1"])["n"] == 1


def test_sin_cuotas_registradas_se_usan_las_de_la_base_y_se_avisa(conn, modelo):
    cursor = conn.cursor()
    ingesta.guardar_partido(cursor, "2026-11-28", "Sup0", "Sup1", "2026/2027", "E0",
                            {"FTHG": 1, "FTAG": 1, "B365H": "2.0", "B365D": "3.5", "B365A": "4.0"})
    partido = crear_partido(date(2026, 11, 28), "Sup0", "Sup1", None, None, temporada="2026/2027")
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    # Se registra "antes", sin cuotas (como la hoja manual), y despues llega el resultado.
    registro.registrar(conn, partido, pred, "hoja", "modelo", ahora=HOY)
    fila = registro.detalle_por_version(conn)["hoja"][0]
    assert fila["cuotas_de_base"] is True
    assert 0.3 < fila["m_local"] < 0.6     # la probabilidad implicita de 2.0/3.5/4.0


def test_la_version_del_modelo_incluye_commit_e_hiperparametros(modelo):
    version = registro.version_modelo(modelo, (-0.043, -0.063))
    assert f"xi={modelo.xi}" in version and f"reg={modelo.regularizacion}" in version
    assert "ascenso=-0.043/-0.063" in version
    assert version.split("|")[0]        # commit (o 'sin-git')
    otra = DixonColes(xi=0.003)
    assert registro.version_modelo(otra) != registro.version_modelo(DixonColes())


def test_la_hoja_manual_se_importa_una_sola_vez(conn):
    import importar_seguimiento as imp
    for local, visitante in (("Man City", "Coventry"), ("Coventry", "Hull")):
        _partido_en_base(conn, date(2026, 8, 29), local, visitante, goles=(1, 0))
    hoja = imp.RUTA_POR_DEFECTO
    if not hoja.exists():
        pytest.skip("falta datos/seguimiento_predicciones.csv")
    primera = imp.importar(hoja, conn)
    # La hoja real tiene 98 partidos (68 del bloque v1 y 30 del v2): 2 en la base.
    assert primera["importadas"] == 2 and primera["sin_partido"] == 96
    segunda = imp.importar(hoja, conn)
    assert segunda["importadas"] == 0 and segunda["ya_estaban"] == 2
    detalle = registro.detalle_por_version(conn)[imp.VERSION_V1]
    assert len(detalle) == 2 and all(f["cuotas_de_base"] is False for f in detalle)
