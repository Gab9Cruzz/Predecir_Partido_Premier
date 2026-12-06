"""Contrafactual 2026/27: el corte de datos no deja pasar el futuro."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from conftest import liga_sintetica

import contrafactual_2026 as cf
from futbol.modelo.ascenso import mapa_ascendidos

CONFIGS = {"base": dict(cf.CONFIG_BASE), "final": {}}


@pytest.fixture(scope="module")
def escenario():
    """Liga sintetica; se regeneran 8 partidos de E0 de la ultima temporada:
    la mitad con una prediccion registrada dos dias antes, la otra sin."""
    partidos = liga_sintetica()
    ultima = max(p.temporada for p in partidos)
    objetivos = [p for p in partidos if p.liga == "E0" and p.temporada == ultima][10:18]
    predicciones = {cf.clave(p.fecha, p.local, p.visitante):
                    [f"{p.fecha - timedelta(days=2)}T10:00:00"]
                    for p in objetivos[::2]}
    cortes = {cf.clave(p.fecha, p.local, p.visitante):
              cf.calcular_corte(p.fecha, predicciones.get(cf.clave(p.fecha, p.local, p.visitante), []))
              for p in objetivos}
    ascendidos = mapa_ascendidos(partidos)
    return partidos, objetivos, predicciones, cortes, ascendidos


def test_calcular_corte():
    partido = date(2026, 11, 29)
    assert cf.calcular_corte(partido, []) == partido
    assert cf.calcular_corte(partido, ["2026-11-27T09:00:00"]) == date(2026, 11, 28)
    # Varias versiones: manda la primera prediccion.
    assert cf.calcular_corte(partido, ["2026-11-28T09:00:00", "2026-11-26"]) == date(2026, 11, 27)
    # Prediccion anotada el dia del partido o despues: nunca entra ese dia.
    assert cf.calcular_corte(partido, ["2026-11-29T20:00:00"]) == partido
    assert cf.calcular_corte(partido, ["2026-12-01"]) == partido


def test_el_corte_excluye_el_dia_del_partido_y_posteriores(escenario):
    partidos, objetivos, predicciones, cortes, ascendidos = escenario
    detalle, avisos = cf.contrafactual(partidos, objetivos, cortes, CONFIGS, ascendidos)
    assert avisos == []
    for nombre in CONFIGS:
        assert len(detalle[nombre]) == len(objetivos)
        for fila in detalle[nombre]:
            k = cf.clave(fila["fecha"], fila["local"], fila["visitante"])
            datos_hasta = date.fromisoformat(fila["datos_hasta"])
            assert datos_hasta < fila["fecha"]
            assert datos_hasta < cortes[k]
            if k in predicciones:
                assert datos_hasta <= date.fromisoformat(predicciones[k][0][:10])


def test_un_corte_posterior_al_partido_falla(escenario):
    partidos, objetivos, _, cortes, ascendidos = escenario
    malos = dict(cortes)
    p = objetivos[0]
    malos[cf.clave(p.fecha, p.local, p.visitante)] = p.fecha + timedelta(days=1)
    with pytest.raises(ValueError):
        cf.contrafactual(partidos, objetivos, malos, CONFIGS, ascendidos)


def test_misma_entrada_misma_salida(escenario):
    partidos, objetivos, _, cortes, ascendidos = escenario
    primera, _ = cf.contrafactual(partidos, objetivos, cortes, CONFIGS, ascendidos)
    segunda, _ = cf.contrafactual(partidos, objetivos, cortes, CONFIGS, ascendidos)
    assert primera == segunda
