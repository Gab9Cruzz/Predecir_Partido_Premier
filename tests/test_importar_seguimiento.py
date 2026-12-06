"""Importador de la hoja manual: bloques, duplicados y formatos mixtos.

Usa tests/datos/hoja_ejemplo.csv (partidos inventados con las 29 columnas
reales de la hoja) y una base SQLite en memoria: nunca la base real.
"""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

import pytest

import importar_seguimiento as imp
import ingesta
from futbol import registro
from init_db import DDL_SCHEMA

HOJA = Path(__file__).parent / "datos" / "hoja_ejemplo.csv"

# Los partidos validos del ejemplo (los de Liverpool-Wolves estan en conflicto).
PARTIDOS = {
    ("Bournemouth", "Everton"): ("2026-08-28", (1, 1)),
    ("Coventry", "Hull"): ("2026-08-28", (1, 0)),
    ("Arsenal", "Chelsea"): ("2026-08-30", (2, 2)),
    ("Liverpool", "Wolves"): ("2026-09-13", (3, 0)),
    ("Man City", "Fulham"): ("2026-11-21", (1, 1)),
    ("Brentford", "Man United"): ("2026-11-22", (0, 2)),
    ("Newcastle", "Sunderland"): ("2026-12-06", (None, None)),
}


@pytest.fixture
def conn():
    conexion = sqlite3.connect(":memory:")
    conexion.executescript(DDL_SCHEMA)
    registro.asegurar_tabla(conexion)
    yield conexion
    conexion.close()


def _cargar_partidos(conn, cambios: dict | None = None) -> None:
    """Deja en la base los partidos del ejemplo (con `cambios` de resultado)."""
    cursor = conn.cursor()
    for (local, visitante), (fecha, goles) in PARTIDOS.items():
        goles = (cambios or {}).get((local, visitante), goles)
        ingesta.guardar_partido(cursor, fecha, local, visitante, "2026/2027", "E0",
                                {"FTHG": goles[0], "FTAG": goles[1]})
    conn.commit()


def _hoja_modificada(tmp_path: Path, cambio) -> Path:
    """Copia la hoja de ejemplo aplicando `cambio(filas)` sobre sus celdas."""
    with HOJA.open(newline="", encoding="utf-8-sig") as f:
        filas = list(csv.reader(f))
    cambio(filas)
    ruta = tmp_path / "hoja.csv"
    with ruta.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(filas)
    return ruta


def _fila(filas: list[list[str]], local: str) -> list[str]:
    return next(f for f in filas if len(f) > 1 and f[1] == local)


def _columna(filas: list[list[str]], nombre: str) -> int:
    return filas[0].index(nombre)


def _por_local(filas: list[dict]) -> dict[str, dict]:
    return {f["local"]: f for f in filas}


def test_separador_asigna_v1_y_v2(tmp_path):
    filas, avisos = imp.leer_hoja(HOJA)
    versiones = {f["local"]: f["version"] for f in filas}
    assert avisos["separador"] is True
    assert versiones == {"Bournemouth": imp.VERSION_V1, "Coventry": imp.VERSION_V1,
                         "Arsenal": imp.VERSION_V1, "Man City": imp.VERSION_V2,
                         "Brentford": imp.VERSION_V2, "Newcastle": imp.VERSION_V2}

    # Sin separador, todo es v1.
    sin_separador = _hoja_modificada(
        tmp_path, lambda fs: fs.remove(next(f for f in fs if "Nuevo Metodo" in f)))
    filas, avisos = imp.leer_hoja(sin_separador)
    assert avisos["separador"] is False
    assert {f["version"] for f in filas} == {imp.VERSION_V1} and len(filas) == 6


def test_el_separador_se_reconoce_sin_tildes_ni_mayusculas(tmp_path):
    def cambio(fs):
        fila = next(f for f in fs if "Nuevo Metodo" in f)
        fila[3], fila[10] = "", "  NUEVO   Método "
    filas, avisos = imp.leer_hoja(_hoja_modificada(tmp_path, cambio))
    assert avisos["separador"] is True
    assert _por_local(filas)["Man City"]["version"] == imp.VERSION_V2


def test_duplicados_exactos_se_ignoran_con_aviso(conn, capsys):
    filas, avisos = imp.leer_hoja(HOJA)
    assert avisos["duplicados"] == 1
    assert [f["local"] for f in filas].count("Bournemouth") == 1
    assert _por_local(filas)["Bournemouth"]["linea"] == 2     # la primera aparicion

    imp.importar(HOJA, conn)
    assert "[!] 1 filas duplicadas ignoradas" in capsys.readouterr().out


def test_duplicado_no_exacto_no_se_importa(conn):
    filas, avisos = imp.leer_hoja(HOJA)
    assert "Liverpool" not in _por_local(filas)
    assert len(avisos["conflictos"]) == 1 and "Liverpool - Wolves" in avisos["conflictos"][0]

    _cargar_partidos(conn)
    imp.importar(HOJA, conn)
    importados = conn.execute(
        """SELECT COUNT(*) FROM predicciones pr JOIN partidos p ON p.id = pr.partido_id
           JOIN equipos e ON e.id = p.equipo_local_id WHERE e.nombre = 'Liverpool'""").fetchone()[0]
    assert importados == 0


def test_acepta_1x2_numerico_y_textual(tmp_path):
    filas, avisos = imp.leer_hoja(HOJA)
    prediccion = {f["local"]: f["prediccion_1x2"] for f in filas}
    assert prediccion["Bournemouth"] == "Local"     # "Local"
    assert prediccion["Man City"] == "Local"        # "1"
    assert prediccion["Brentford"] == "Visitante"   # "2"
    assert prediccion["Newcastle"] == "Local"       # "local"
    assert avisos["1x2_incoherente"] == [] and avisos["formato"] == []

    # "X" se acepta, pero si no es lo mas probable es un error de transcripcion:
    # se avisa y la fila se importa igual.
    def con_x(fs):
        _fila(fs, "Arsenal")[_columna(fs, "Predicción 1X2")] = "x"
    filas, avisos = imp.leer_hoja(_hoja_modificada(tmp_path, con_x))
    assert _por_local(filas)["Arsenal"]["prediccion_1x2"] == "Empate"
    assert len(avisos["1x2_incoherente"]) == 1 and "Arsenal" in avisos["1x2_incoherente"][0]

    # Un valor desconocido: aviso de formato y la fila se omite.
    def desconocido(fs):
        _fila(fs, "Arsenal")[_columna(fs, "Predicción 1X2")] = "Gana"
    filas, avisos = imp.leer_hoja(_hoja_modificada(tmp_path, desconocido))
    assert "Arsenal" not in _por_local(filas)
    assert len(avisos["formato"]) == 1 and "Arsenal" in avisos["formato"][0]


def test_normaliza_marcador_con_espacios(tmp_path):
    filas, _ = imp.leer_hoja(HOJA)
    assert _por_local(filas)["Man City"]["marcador_top"] == "2-0"     # "2 - 0"
    assert _por_local(filas)["Bournemouth"]["marcador_top"] == "1-1"  # "1-1"

    def raros(fs):
        _fila(fs, "Arsenal")[_columna(fs, "Marcador top (predicho)")] = " 2 -0 "
        _fila(fs, "Coventry")[_columna(fs, "Marcador top (predicho)")] = "2:0"
    filas, avisos = imp.leer_hoja(_hoja_modificada(tmp_path, raros))
    assert _por_local(filas)["Arsenal"]["marcador_top"] == "2-0"
    assert "Coventry" not in _por_local(filas)
    assert len(avisos["formato"]) == 1 and "Coventry" in avisos["formato"][0]


def test_marcador_real_distinto_de_los_goles_es_error_de_formato(tmp_path):
    def cambio(fs):
        _fila(fs, "Arsenal")[_columna(fs, "Marcador real")] = "2-1"
    filas, avisos = imp.leer_hoja(_hoja_modificada(tmp_path, cambio))
    assert "Arsenal" not in _por_local(filas)
    assert len(avisos["formato"]) == 1 and "Arsenal" in avisos["formato"][0]


def test_probabilidad_vacia_es_none():
    filas, avisos = imp.leer_hoja(HOJA)
    brentford = _por_local(filas)["Brentford"]
    assert brentford["p_ambos_marcan"] is None
    assert brentford["p_local"] == pytest.approx(0.275)
    assert avisos["formato"] == []


def test_fila_sin_resultado_se_importa(conn):
    filas, _ = imp.leer_hoja(HOJA)
    newcastle = _por_local(filas)["Newcastle"]
    assert newcastle["goles_local"] is None and newcastle["goles_visitante"] is None

    _cargar_partidos(conn)
    imp.importar(HOJA, conn)
    fila = conn.execute(
        """SELECT pr.version_modelo, p.goles_local FROM predicciones pr
           JOIN partidos p ON p.id = pr.partido_id
           JOIN equipos e ON e.id = p.equipo_local_id WHERE e.nombre = 'Newcastle'""").fetchone()
    assert fila == (imp.VERSION_V2, None)


def test_importar_no_duplica_al_repetir(conn):
    _cargar_partidos(conn)
    primera = imp.importar(HOJA, conn)
    assert primera["importadas"] == 6 and primera["sin_partido"] == 0
    segunda = imp.importar(HOJA, conn)
    assert segunda["importadas"] == 0 and segunda["ya_estaban"] == 6
    conteo = dict(conn.execute(
        "SELECT version_modelo, COUNT(*) FROM predicciones GROUP BY 1").fetchall())
    assert conteo == {imp.VERSION_V1: 3, imp.VERSION_V2: 3}


def test_leyenda_y_filas_vacias_se_ignoran():
    filas, avisos = imp.leer_hoja(HOJA)
    assert len(filas) == 6
    assert all(f["local"] and f["visitante"] for f in filas)
    assert avisos == {"separador": True, "duplicados": 1, "conflictos": avisos["conflictos"],
                      "formato": [], "1x2_incoherente": []}
    assert len(avisos["conflictos"]) == 1


def test_resultado_distinto_de_la_base_avisa(conn, capsys):
    _cargar_partidos(conn, cambios={("Coventry", "Hull"): (0, 1)})
    cuenta = imp.importar(HOJA, conn)
    assert len(cuenta["resultado_distinto"]) == 1
    aviso = cuenta["resultado_distinto"][0]
    assert "Coventry - Hull" in aviso and "1-0" in aviso and "0-1" in aviso
    assert "Resultado distinto" in capsys.readouterr().out
    # El importador no toca la tabla de partidos: manda la base.
    goles = conn.execute(
        """SELECT p.goles_local, p.goles_visitante FROM partidos p
           JOIN equipos e ON e.id = p.equipo_local_id WHERE e.nombre = 'Coventry'""").fetchone()
    assert goles == (0, 1)


def test_bloques_filtra_lo_importado(conn):
    _cargar_partidos(conn)
    cuenta = imp.importar(HOJA, conn, bloques=("v1",))
    assert cuenta["importadas"] == 3
    versiones = {v for (v,) in conn.execute("SELECT DISTINCT version_modelo FROM predicciones")}
    assert versiones == {imp.VERSION_V1}

    cuenta = imp.importar(HOJA, conn, bloques=("v2",))
    assert cuenta["importadas"] == 3 and cuenta["ya_estaban"] == 0

    with pytest.raises(ValueError):
        imp.importar(HOJA, conn, bloques=("v3",))


def test_xg_vacio_es_error_de_formato(tmp_path):
    # lambda_local es NOT NULL en la tabla: sin xG la fila no se puede importar.
    def cambio(fs):
        _fila(fs, "Arsenal")[_columna(fs, "xG Local")] = ""
    filas, avisos = imp.leer_hoja(_hoja_modificada(tmp_path, cambio))
    assert "Arsenal" not in _por_local(filas)
    assert len(avisos["formato"]) == 1 and "Arsenal" in avisos["formato"][0]


def _automatica(conn, local: str, version: str = "abc|xi=1", **cambios) -> None:
    """Inserta una prediccion automatica copiada de la fila de la hoja (con `cambios`)."""
    filas, _ = imp.leer_hoja(HOJA)
    fila = {**_por_local(filas)[local], **cambios}
    partido_id = imp._buscar_partido(conn, fila)[0]
    conn.execute(
        f"""INSERT INTO predicciones (fecha_prediccion, partido_id, version_modelo, origen,
                lambda_local, lambda_visitante, marcador_top, {", ".join(imp.CAMPOS_AUDITADOS)})
            VALUES (?, ?, ?, 'automatico', ?, ?, ?, {", ".join("?" * len(imp.CAMPOS_AUDITADOS))})""",
        ("2026-11-20T10:00:00", partido_id, version, fila["lambda_local"],
         fila["lambda_visitante"], fila["marcador_top"],
         *(fila[c] for c in imp.CAMPOS_AUDITADOS)))
    conn.commit()


def test_auditoria_de_transcripcion(conn):
    _cargar_partidos(conn)
    # Man City: igual salvo redondeo; Newcastle: 2 puntos de mas y otro marcador;
    # Brentford: sin prediccion automatica.
    _automatica(conn, "Man City", p_local=0.6894)
    _automatica(conn, "Newcastle", p_local=0.606, marcador_top="2-1")
    filas, _ = imp.leer_hoja(HOJA)
    auditoria = imp.auditar_transcripcion(filas, conn)

    assert auditoria["comparadas"] == 2
    assert auditoria["sin_automatica"] == ["Brentford - Man United"]
    assert auditoria["max_diferencia"] == pytest.approx(0.02)
    assert len(auditoria["diferencias"]) == 2
    assert all("Newcastle" in d for d in auditoria["diferencias"])
    assert any("p_local" in d for d in auditoria["diferencias"])
    assert any("marcador" in d for d in auditoria["diferencias"])
    # Solo lectura: no cambia la tabla.
    assert conn.execute("SELECT COUNT(*) FROM predicciones").fetchone()[0] == 2
