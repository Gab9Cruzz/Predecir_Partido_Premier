"""Registro automatico de predicciones: reglas de auditoria y evaluacion."""

from __future__ import annotations

import csv
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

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


# ------------------------------------------------------------ hoja exportada

HOJA_EJEMPLO = Path(__file__).parent / "datos" / "hoja_ejemplo.csv"


def _registrar_jornada(conn, modelo):
    """Dos partidos registrados el 20-nov: el del 25 con cuotas y resultado
    2-0; el del 28 sin cuotas y sin jugar."""
    jugado = _partido_en_base(conn, date(2026, 11, 25), "Sup0", "Sup1", **CUOTAS)
    pendiente = _partido_en_base(conn, date(2026, 11, 28), "Sup2", "Sup3")
    for partido in (jugado, pendiente):
        pred = modelo.predecir(partido.local, partido.visitante, liga="E0", estricto=True)
        assert registro.registrar(conn, partido, pred, "v1", "mercado", ahora=HOY) == "registrada"
    ingesta.guardar_partido(conn.cursor(), "2026-11-25", "Sup0", "Sup1", "2026/2027", "E0",
                            {"FTHG": 2, "FTAG": 0})
    conn.commit()


def test_la_migracion_agrega_p_marcador_top_y_es_idempotente():
    conexion = sqlite3.connect(":memory:")
    conexion.executescript(DDL_SCHEMA)
    vieja = registro.DDL_PREDICCIONES.replace(
        "    p_marcador_top    REAL,               -- probabilidad del marcador top (desde D-04)\n", "")
    assert vieja != registro.DDL_PREDICCIONES
    conexion.executescript(vieja)
    ingesta.guardar_partido(conexion.cursor(), "2026-11-28", "Sup0", "Sup1", "2026/2027", "E0",
                            {"FTHG": None, "FTAG": None})
    conexion.execute("""INSERT INTO predicciones (fecha_prediccion, partido_id, version_modelo,
                        lambda_local, lambda_visitante, p_local, p_empate, p_visitante)
                        VALUES ('2026-11-20', 1, 'vieja', 1.5, 1.0, 0.5, 0.3, 0.2)""")
    registro.asegurar_tabla(conexion)
    registro.asegurar_tabla(conexion)      # la segunda vez no hace nada
    columnas = [f[1] for f in conexion.execute("PRAGMA table_info(predicciones)")]
    assert columnas.count("p_marcador_top") == 1
    # La fila anterior queda vacia: no se inventa.
    assert conexion.execute("SELECT p_marcador_top, p_local FROM predicciones").fetchone() == (None, 0.5)
    conexion.close()


def test_registrar_guarda_la_probabilidad_del_marcador_top(conn, modelo):
    partido = _partido_en_base(conn, date(2026, 11, 28))
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    registro.registrar(conn, partido, pred, "v1", "modelo", ahora=HOY)
    top, p_top = conn.execute("SELECT marcador_top, p_marcador_top FROM predicciones").fetchone()
    assert (top, p_top) == (pred.marcadores_probables[0][0], pytest.approx(pred.marcadores_probables[0][1]))


def test_la_hoja_exportada_tiene_las_columnas_de_la_manual(conn, modelo, tmp_path):
    with HOJA_EJEMPLO.open(encoding="utf-8-sig", newline="") as f:
        cabecera_manual = next(csv.reader(f))
    assert list(registro.COLUMNAS_HOJA) == cabecera_manual

    _registrar_jornada(conn, modelo)
    ruta = tmp_path / "salida" / "hoja.csv"
    registro.guardar_hoja(registro.filas_hoja(conn), ruta)
    with ruta.open(encoding="utf-8", newline="") as f:
        lector = csv.reader(f)
        cabecera = next(lector)
        filas = list(lector)
    assert cabecera == cabecera_manual + list(registro.COLUMNAS_EXTRA)
    assert len(cabecera) == 38 and cabecera[-9:] == list(registro.COLUMNAS_EXTRA)
    assert len(filas) == 2 and all(len(f) == 38 for f in filas)


def test_desde_filtra_por_fecha_del_partido(conn, modelo):
    _registrar_jornada(conn, modelo)
    assert [f["Fecha partido"] for f in registro.filas_hoja(conn)] == ["2026-11-25", "2026-11-28"]
    assert [f["Fecha partido"] for f in registro.filas_hoja(conn, date(2026, 11, 26))] == ["2026-11-28"]
    assert [f["Fecha partido"] for f in registro.filas_hoja(conn, date(2026, 11, 25))] == [
        "2026-11-25", "2026-11-28"]
    assert registro.filas_hoja(conn, version="otra") == []


def test_partido_sin_resultado_sale_con_resultado_vacio(conn, modelo):
    _registrar_jornada(conn, modelo)
    pendiente = registro.filas_hoja(conn)[1]
    assert pendiente["Local"] == "Sup2"
    for columna in ("Goles reales Local", "Goles reales Visitante", "Marcador real",
                    "Resultado real 1X2", "Acierto 1X2", "Acierto marcador exacto",
                    "Acierto +2.5 goles", "Acierto Ambos Marcan"):
        assert pendiente[columna] == ""
    # Sin cuotas guardadas ni en la base: mercado vacio.
    assert pendiente["Cuota Local"] == "" and pendiente["Prob. mercado Local %"] == ""
    assert pendiente["Cuotas de la base"] == "No"


def test_el_formato_es_el_de_la_hoja(conn, modelo):
    _registrar_jornada(conn, modelo)
    fila = registro.filas_hoja(conn)[0]
    porcentaje = re.compile(r"^\d{1,3}\.\d$")
    for columna in ("Prob. marcador top %", "Prob. Local %", "Prob. Empate %", "Prob. Visitante %",
                    "Prob. +1.5 goles %", "Prob. +2.5 goles %", "Prob. +3.5 goles %",
                    "Prob. Ambos Marcan %", "Prob. Local -1.5 %", "Prob. Doble Op. 1X %",
                    "Prob. Doble Op. X2 %", "Prob. mercado Local %"):
        assert porcentaje.match(fila[columna]), (columna, fila[columna])
    assert re.match(r"^\d+-\d+$", fila["Marcador top (predicho)"])
    assert fila["Marcador real"] == "2-0" and fila["Resultado real 1X2"] == "Local"
    assert fila["Predicción 1X2"] in ("Local", "Empate", "Visitante")
    p = {k: float(fila[f"Prob. {k} %"]) for k in ("Local", "Empate", "Visitante")}
    assert fila["Predicción 1X2"] == max(p, key=p.get)
    assert fila["Acierto 1X2"] == ("Sí" if fila["Predicción 1X2"] == "Local" else "No")
    assert all(fila[c] in ("Sí", "No") for c in (
        "Acierto marcador exacto", "Acierto +2.5 goles", "Acierto Ambos Marcan"))
    assert fila["Acierto Ambos Marcan"] == ("Sí" if float(fila["Prob. Ambos Marcan %"]) < 50 else "No")
    assert float(fila["Cuota justa Local"]) == pytest.approx(100 / p["Local"], abs=0.02)
    assert float(fila["Prob. Doble Op. 1X %"]) == pytest.approx(p["Local"] + p["Empate"], abs=0.11)
    assert (fila["Cuota Local"], fila["Cuota Empate"], fila["Cuota Visitante"]) == ("2.00", "3.50", "4.00")
    assert fila["Cuotas de la base"] == "No" and fila["Versión"] == "v1"
    assert fila["Fecha registro"] == "2026-11-20" and fila["Fecha partido"] == "2026-11-25"


def test_ida_y_vuelta_con_el_importador(conn, modelo, tmp_path):
    import importar_seguimiento as imp
    _registrar_jornada(conn, modelo)
    ruta = tmp_path / "hoja.csv"
    registro.guardar_hoja(registro.filas_hoja(conn), ruta)
    filas, avisos = imp.leer_hoja(ruta)
    assert avisos == {"separador": False, "duplicados": 0, "conflictos": [], "formato": [],
                      "1x2_incoherente": []}
    assert [(f["local"], f["goles_local"]) for f in filas] == [("Sup0", 2), ("Sup2", None)]
    registrada = conn.execute("SELECT p_local FROM predicciones ORDER BY id").fetchone()[0]
    assert filas[0]["p_local"] == pytest.approx(registrada, abs=0.0005)


def test_configuracion_ignora_commit_y_sucio():
    limpia = "5a937c3|xi=0.0018|reg=0.5|ascenso=-0.043/-0.063"
    sucia = "5a937c3+sucio|xi=0.0018|reg=0.5|ascenso=-0.043/-0.063"
    otra = "b344238|xi=0.0018|reg=0.5|ascenso=-0.043/-0.063"
    assert registro.configuracion(limpia) == registro.configuracion(sucia) == \
        registro.configuracion(otra) == "xi=0.0018|reg=0.5|ascenso=-0.043/-0.063"
    assert registro.configuracion("hoja-manual-v1") == "hoja-manual-v1"
    assert registro.configuracion("abc|xi=1") != registro.configuracion("abc|xi=2")

    def fila(dia, local, datos_hasta):
        return {"fecha": date(2026, 11, dia), "local": local, "visitante": "B",
                "datos_hasta": datos_hasta}
    juntas = registro.detalle_por_configuracion({
        sucia: [fila(28, "C", "2026-11-27"), fila(21, "A", "2026-11-21")],
        limpia: [fila(21, "A", "2026-11-20"), fila(22, "D", "2026-11-21")],
        "hoja-manual-v1": [fila(1, "E", "2026-10-31")],
    })
    assert set(juntas) == {registro.configuracion(limpia), "hoja-manual-v1"}
    nuevas = juntas[registro.configuracion(limpia)]
    # Un partido repetido con dos commits cuenta una vez: la primera prediccion.
    assert [(f["local"], f["datos_hasta"]) for f in nuevas] == [
        ("A", "2026-11-20"), ("D", "2026-11-21"), ("C", "2026-11-27")]


# -------------------------------------------------- hallazgos de docs/auditoria_v2.md

CANDIDATA = {"peso_corto": 0.5, "xi_corto": 0.006}


def _version(commit, **config):
    hiper = DixonColes(**config).hiperparametros()
    return "|".join([commit, *(f"{k}={v}" for k, v in hiper.items()), "ascenso=-0.043/-0.063"])


def test_la_hoja_tiene_una_fila_por_partido_y_se_puede_reimportar(conn, modelo, tmp_path):
    import importar_seguimiento as imp
    partido = _partido_en_base(conn, date(2026, 11, 28), **CUOTAS)
    pred = modelo.predecir("Sup0", "Sup1", liga="E0", estricto=True)
    # La candidata primero, y la actual con dos commits.
    for version, hora in ((_version("c1", **CANDIDATA), 9), (_version("c1"), 10), (_version("c0"), 11)):
        assert registro.registrar(conn, partido, pred, version, "mercado",
                                  ahora=HOY.replace(hour=hora)) == "registrada"
    filas = registro.filas_hoja(conn)
    assert [f["Versión"] for f in filas] == [_version("c1")]
    ruta = tmp_path / "hoja.csv"
    registro.guardar_hoja(filas, ruta)
    leidas, avisos = imp.leer_hoja(ruta)
    assert len(leidas) == 1 and avisos["conflictos"] == [] and avisos["duplicados"] == 0
    # Con --version se puede pedir la candidata.
    assert len(registro.filas_hoja(conn, version=_version("c1", **CANDIDATA))) == 1


def test_es_candidata():
    assert registro.es_candidata(_version("abc", **CANDIDATA))
    assert not registro.es_candidata(_version("abc+sucio"))
    assert not registro.es_candidata("hoja-manual-v1")


def test_solo_se_emparejan_predicciones_de_la_misma_tanda():
    def fila(local, momento, p):
        return {"fecha": date(2027, 1, 9), "local": local, "visitante": "Z",
                "datos_hasta": momento[:10], "registrada_en": momento, "p_local": p}
    a, b = _version("c1"), _version("c1", **CANDIDATA)
    por_version = {
        a: [fila("A", "2027-01-02T10:00:00", 0.1), fila("B", "2027-01-02T10:00:00", 0.2)],
        _version("c2"): [fila("A", "2027-01-08T10:00:00", 0.3)],
        b: [fila("A", "2027-01-08T10:00:00", 0.4), fila("B", "2027-01-08T10:00:00", 0.5)],
    }
    nuevas, viejas, descartados = registro.emparejar(
        por_version, registro.configuracion(b), registro.configuracion(a))
    # A: la tanda comun es la del dia 8, no la primera de la actual. B: ninguna.
    assert [(n["p_local"], v["p_local"]) for n, v in zip(nuevas, viejas)] == [(0.4, 0.3)]
    assert descartados == 1


def test_si_git_no_responde_el_arbol_cuenta_como_sucio(monkeypatch, tmp_path):
    monkeypatch.setattr(registro, "_git", lambda *a: None)
    monkeypatch.setattr(registro, "RAIZ", tmp_path)
    assert registro.arbol_sucio() is False       # sin repositorio
    (tmp_path / ".git").mkdir()
    assert registro.arbol_sucio() is True
