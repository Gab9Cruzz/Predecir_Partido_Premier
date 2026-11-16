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
