"""La ingesta desde football-data.co.uk (sin red: todo con CSV de juguete)."""

from __future__ import annotations

import sqlite3
from datetime import date

import pytest

import ingesta
from init_db import DDL_SCHEMA

CABECERA = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,B365H,B365D,B365A"


def test_leer_csv_no_pierde_las_filas_con_comas_de_sobra():
    """Regresion: asi se perdian 282 partidos del historico (ver ingesta.leer_csv)."""
    cuerpo = "\n".join([
        CABECERA,
        "E0,16/08/03,Arsenal,Everton,2,1,H,10,5,6,2,1.5,3.5,6.0",
        "E0,16/08/03,Leeds,Newcastle,2,2,D,9,8,4,4,2.4,3.2,2.7,,,,,",     # 5 comas de sobra
        "E0,17/08/03,Chelsea,Liverpool,1,2,A,7,11,3,5",                   # fila corta
        ",,,,,,,,,,,,,",                                                  # linea vacia
        "",
    ])
    df = ingesta.leer_csv(cuerpo)
    assert list(df["HomeTeam"]) == ["Arsenal", "Leeds", "Chelsea"]
    assert ingesta.safe_int(df.iloc[1]["FTAG"]) == 2
    assert ingesta.safe_float(df.iloc[1]["B365A"]) == 2.7
    assert ingesta.safe_float(df.iloc[2]["B365H"]) is None      # la fila corta se rellena


def test_leer_csv_descarta_columnas_sin_nombre_y_repetidas():
    df = ingesta.leer_csv("Div,Date,,HomeTeam,Date,\nE0,01/01/20,x,Leeds,02/02/20,y\n")
    assert list(df.columns) == ["Div", "Date", "HomeTeam"]
    assert df.iloc[0]["Date"] == "01/01/20"


def test_fechas_y_numeros():
    assert ingesta.parsear_fecha("19/08/2000") == "2000-08-19"
    assert ingesta.parsear_fecha("19/08/00") == "2000-08-19"
    assert ingesta.parsear_fecha("no es fecha") is None
    assert ingesta.parsear_fecha(None) is None
    assert ingesta.safe_int("3") == 3 and ingesta.safe_int("3.0") == 3
    assert ingesta.safe_int("") is None and ingesta.safe_float("x") is None


@pytest.mark.parametrize("hoy, esperada", [
    (date(2026, 8, 15), "2026/2027"),
    (date(2026, 7, 1), "2026/2027"),
    (date(2026, 6, 30), "2025/2026"),
    (date(2027, 1, 10), "2026/2027"),
    (date(2027, 5, 23), "2026/2027"),
])
def test_temporada_en_curso(hoy, esperada):
    assert ingesta.temporada_en_curso(hoy) == esperada


def test_codigos_y_urls_de_temporada():
    assert ingesta.codigo_temporada("2026/2027") == "2627"
    assert ingesta.codigo_temporada("1999/2000") == "9900"
    assert ingesta.url_temporada("2000/2001", "E1").endswith("/mmz4281/0001/E1.csv")
    assert ingesta.generar_temporadas(2024, 2026) == ["2024/2025", "2025/2026", "2026/2027"]


def test_cuotas_prefiere_pinnacle_y_separa_cierre_de_pre_partido():
    fila = {
        "PSH": "2.10", "PSD": "3.40", "PSA": "3.60",
        "B365H": "2.05", "B365D": "3.30", "B365A": "3.50",
        "PSCH": "2.20", "PSCD": "3.35", "PSCA": "3.45",
        "B365>2.5": "1.90", "B365<2.5": "1.95",
        "AHh": "-0.5", "B365AHH": "2.02", "B365AHA": "1.88",
    }
    cuotas = {c[0]: c[1:] for c in ingesta.extraer_cuotas(fila)}
    assert cuotas["1x2"] == (0.0, 2.10, 3.40, 3.60)
    assert cuotas["1x2_cierre"] == (0.0, 2.20, 3.35, 3.45)
    assert cuotas["over_under"] == (2.5, 1.90, None, 1.95)
    assert cuotas["handicap_asiatico"] == (-0.5, 2.02, None, 1.88)
    assert "over_under_cierre" not in cuotas


def test_cuotas_no_mezcla_casas_dentro_de_un_partido():
    """Si a Pinnacle le falta un precio, se usa Bet365 entera, no un hibrido."""
    fila = {"PSH": "2.10", "PSD": "", "PSA": "3.60",
            "B365H": "2.05", "B365D": "3.30", "B365A": "3.50"}
    assert ingesta.extraer_cuotas(fila) == [("1x2", 0.0, 2.05, 3.30, 3.50)]
    assert ingesta.extraer_cuotas({"B365H": "2.05"}) == []


# ------------------------------------------------------------------ escritura

@pytest.fixture
def conn():
    conexion = sqlite3.connect(":memory:")
    conexion.executescript(DDL_SCHEMA)
    yield conexion
    conexion.close()


def _guardar(conn, fecha, local, visitante, goles=(None, None), liga="E0",
             temporada="2026/2027", **extra):
    fila = {"FTHG": goles[0], "FTAG": goles[1], **extra}
    return ingesta.guardar_partido(conn.cursor(), fecha, local, visitante, temporada, liga, fila)


def _partidos(conn):
    return conn.execute(
        "SELECT fecha, goles_local, goles_visitante FROM partidos ORDER BY id").fetchall()


def test_un_proximo_partido_se_completa_en_la_misma_fila(conn):
    pendiente = _guardar(conn, "2026-11-21", "Arsenal", "Chelsea",
                         B365H="1.80", B365D="3.60", B365A="4.50")
    jugado = _guardar(conn, "2026-11-21", "Arsenal", "Chelsea", goles=("2", "1"), HS="14",
                      B365H="1.75", B365D="3.70", B365A="4.75")
    assert pendiente == jugado
    assert _partidos(conn) == [("2026-11-21", 2, 1)]
    # Las cuotas se quedan con la ultima version y no se duplican.
    assert conn.execute("SELECT cuota_local FROM cuotas_cierre").fetchall() == [(1.75,)]
    assert conn.execute("SELECT tiros_local FROM estadisticas_partido").fetchall() == [(14,)]


def test_un_partido_aplazado_cambia_de_fecha_en_vez_de_duplicarse(conn):
    _guardar(conn, "2026-11-21", "Arsenal", "Chelsea")
    _guardar(conn, "2026-12-03", "Arsenal", "Chelsea")
    assert _partidos(conn) == [("2026-12-03", None, None)]


def test_un_resultado_cargado_no_se_pisa_con_una_fila_sin_goles(conn):
    _guardar(conn, "2026-11-21", "Arsenal", "Chelsea", goles=("2", "1"))
    _guardar(conn, "2026-11-21", "Arsenal", "Chelsea")      # fixtures.csv viejo
    assert _partidos(conn) == [("2026-11-21", 2, 1)]


def test_el_mismo_cruce_en_otra_temporada_o_invertido_es_otro_partido(conn):
    _guardar(conn, "2026-11-21", "Arsenal", "Chelsea", goles=("2", "1"))
    _guardar(conn, "2027-03-02", "Chelsea", "Arsenal", goles=("0", "0"))
    _guardar(conn, "2027-11-20", "Arsenal", "Chelsea", goles=("1", "1"), temporada="2027/2028")
    assert len(_partidos(conn)) == 3


def test_cargar_dataframe_salta_pendientes_si_se_piden_solo_jugados(conn):
    cuerpo = "\n".join([
        CABECERA,
        "E0,16/08/26,Arsenal,Everton,2,1,H,10,5,6,2,1.5,3.5,6.0",
        "E0,23/08/26,Leeds,Newcastle,,,,,,,,2.4,3.2,2.7",
    ])
    df = ingesta.leer_csv(cuerpo)
    assert ingesta.cargar_dataframe(conn, df, "2026/2027", "E0", solo_jugados=True) == (1, 0)
    assert ingesta.cargar_dataframe(conn, df, "2026/2027", "E0") == (2, 0)
    assert _partidos(conn) == [("2026-08-16", 2, 1), ("2026-08-23", None, None)]


def test_liga_actual_sigue_al_ultimo_partido_del_equipo(conn):
    _guardar(conn, "2025-09-01", "Leeds", "Hull", goles=("1", "0"), liga="E1",
             temporada="2025/2026")
    _guardar(conn, "2026-09-01", "Leeds", "Arsenal", goles=("0", "2"), liga="E0")
    ingesta.refrescar_liga_actual(conn)
    ligas = dict(conn.execute("SELECT nombre, liga_actual FROM equipos"))
    assert ligas == {"Leeds": "E0", "Hull": "E1", "Arsenal": "E0"}
    # Hull y Arsenal estan en el catalogo; un club inventado no tendria codigo.
    assert ingesta.equipos_sin_codigo(conn) == []
