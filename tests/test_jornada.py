"""La deduccion de la proxima jornada a partir del calendario."""

from __future__ import annotations

from datetime import date

from futbol.fuentes.base import Partido
from futbol.fuentes.bd_local import siguiente_jornada

HOY = date(2026, 11, 20)


def _p(dia: int, local: str, visitante: str, mes: int = 11) -> Partido:
    return Partido(fecha=date(2026, mes, dia), liga="E0", liga_nombre="Premier League",
                   temporada="2026/27", local=local, visitante=visitante)


def test_sin_partidos_no_hay_jornada():
    assert siguiente_jornada([], HOY) == []


def test_los_partidos_con_fecha_pasada_no_cuentan():
    assert siguiente_jornada([_p(10, "A", "B")], HOY) == []


def test_la_jornada_corta_cuando_un_equipo_repite():
    calendario = [_p(21, "A", "B"), _p(22, "C", "D"), _p(23, "E", "F"),
                  _p(25, "A", "C"), _p(26, "B", "E")]
    jornada = siguiente_jornada(calendario, HOY)
    assert [(p.local, p.visitante) for p in jornada] == [("A", "B"), ("C", "D"), ("E", "F")]


def test_la_jornada_corta_tras_un_hueco_largo():
    calendario = [_p(21, "A", "B"), _p(22, "C", "D"), _p(29, "E", "F")]
    assert len(siguiente_jornada(calendario, HOY)) == 2


def test_un_aplazado_viejo_no_arrastra_la_jornada():
    calendario = [_p(1, "E", "F"), _p(21, "A", "B"), _p(22, "C", "D")]
    jornada = siguiente_jornada(calendario, HOY)
    assert [(p.local, p.visitante) for p in jornada] == [("A", "B"), ("C", "D")]


# ------------------------------------------- registro por defecto en --all (D-02)

import sqlite3  # noqa: E402
from datetime import timedelta  # noqa: E402

import pytest  # noqa: E402
from conftest import crear_partido, liga_sintetica  # noqa: E402

import ingesta  # noqa: E402
import predecir  # noqa: E402
from futbol import registro  # noqa: E402
from init_db import DDL_SCHEMA  # noqa: E402


@pytest.fixture
def entorno(monkeypatch, tmp_path, capsys):
    """Base temporal con dos partidos de la proxima fecha y la liga sintetica
    como historico. Devuelve una funcion que corre la CLI y otra que cuenta
    las predicciones guardadas."""
    historico = liga_sintetica()
    temporada = max(p.temporada for p in historico)
    hoy = date.today()
    proximos = [crear_partido(hoy + timedelta(days=2), "Sup0", "Sup1", None, None,
                              temporada=temporada),
                crear_partido(hoy + timedelta(days=3), "Sup2", "Sup3", None, None,
                              temporada=temporada)]
    base = tmp_path / "base.db"
    conn = sqlite3.connect(base)
    conn.executescript(DDL_SCHEMA)
    for p in proximos:
        ingesta.guardar_partido(conn.cursor(), p.fecha.isoformat(), p.local, p.visitante,
                                temporada, "E0", {"FTHG": None, "FTAG": None})
    conn.commit()
    conn.close()
    monkeypatch.setattr(predecir.bd_local, "DB_PATH", base)
    monkeypatch.setattr(predecir.bd_local, "cargar_proximos", lambda: list(proximos))
    monkeypatch.setattr(predecir.bd_local, "cargar_para_ajuste", lambda: list(historico))
    estado = {"sucio": False}
    monkeypatch.setattr(registro, "arbol_sucio", lambda: estado["sucio"])

    def correr(*argumentos: str) -> str:
        args = predecir.construir_parser().parse_args(predecir.traducir_atajos(list(argumentos)))
        args.func(args)
        return capsys.readouterr().out

    def contar() -> int:
        with sqlite3.connect(base) as c:
            tabla = c.execute("SELECT 1 FROM sqlite_master WHERE name = 'predicciones'").fetchone()
            return c.execute("SELECT COUNT(*) FROM predicciones").fetchone()[0] if tabla else 0

    return correr, contar, estado


AVISO = "partidos de esta fecha no estan registrados con la version actual. Usa --registrar."


def test_decidir_registro():
    assert registro.decidir_registro(True, False, True) == (True, None)
    assert registro.decidir_registro(False, True, False) == (False, None)
    assert registro.decidir_registro(None, False, False) == (False, None)
    assert registro.decidir_registro(None, True, False) == (True, None)
    registrar, aviso = registro.decidir_registro(None, True, True)
    assert registrar is False and "--registrar" in aviso


def test_aviso_si_faltan_registros(entorno):
    correr, contar, _ = entorno
    salida = correr("--all", "--resumen", "--no-registrar")
    assert f"AVISO: 2 de 2 {AVISO}" in salida
    assert contar() == 0


def test_sin_aviso_si_todo_registrado(entorno):
    correr, contar, _ = entorno
    correr("--all", "--resumen", "--registrar")
    assert contar() == 2
    salida = correr("--all", "--resumen", "--no-registrar")
    assert "AVISO" not in salida


def test_all_registra_por_defecto(entorno):
    correr, contar, _ = entorno
    salida = correr("--all", "--resumen")
    assert contar() == 2 and "2 registradas" in salida and "AVISO" not in salida
    # Repetir no duplica ni sobrescribe.
    correr("--all", "--resumen")
    assert contar() == 2


def test_no_registrar_lo_desactiva(entorno):
    correr, contar, _ = entorno
    correr("--all", "--resumen", "--no-registrar")
    assert contar() == 0
    with pytest.raises(SystemExit):        # no se pueden pedir las dos cosas
        predecir.construir_parser().parse_args(["proximos", "--registrar", "--no-registrar"])


def test_arbol_sucio_no_registra_por_defecto(entorno):
    correr, contar, estado = entorno
    estado["sucio"] = True
    salida = correr("--all", "--resumen")
    assert contar() == 0
    assert "cambios sin commitear" in salida and f"AVISO: 2 de 2 {AVISO}" in salida
    # Con --registrar explicito, si.
    correr("--all", "--resumen", "--registrar")
    assert contar() == 2


def test_proximos_sin_jornada_no_cambia(entorno):
    correr, contar, _ = entorno
    salida = correr("proximos")
    assert contar() == 0 and "AVISO" not in salida
    assert predecir.construir_parser().parse_args(["proximos"]).registrar is None
