"""El backtest no puede ver el futuro.

Es la garantia mas importante del proyecto: si una prediccion usa aunque sea
un partido de su misma fecha o posterior, todas las metricas mienten.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from futbol import backtest
from futbol.modelo.dixon_coles import DixonColes

OPCIONES = dict(dias_minimos=300, refit_cada_dias=7, verboso=False,
                evaluar_ligas={"E0"}, correccion_ascenso=(-0.043, -0.063))


@pytest.fixture(scope="module")
def resultado(partidos_sinteticos):
    return backtest.ejecutar(partidos_sinteticos, **OPCIONES)


def test_ningun_modelo_se_ajusta_con_partidos_de_la_fecha_evaluada_o_posteriores(resultado):
    assert resultado.detalle
    for fila in resultado.detalle:
        assert date.fromisoformat(fila["datos_hasta"]) < fila["fecha"], fila


def test_cada_ajuste_recibe_solo_partidos_anteriores(partidos_sinteticos, monkeypatch):
    """Lo mismo, pero espiando lo que de verdad le llega a ajustar()."""
    ajustes = []
    ajustar_real = DixonColes.ajustar

    def espia(self, partidos, referencia=None):
        ajustes.append((referencia, max(p.fecha for p in partidos)))
        return ajustar_real(self, partidos, referencia=referencia)

    monkeypatch.setattr(DixonColes, "ajustar", espia)
    backtest.ejecutar(partidos_sinteticos, **OPCIONES)

    assert len(ajustes) > 5
    for referencia, ultima_fecha in ajustes:
        assert ultima_fecha < referencia


def test_cambiar_el_futuro_no_cambia_las_predicciones_del_pasado(partidos_sinteticos, resultado):
    """Prueba de envenenamiento: se alteran todos los resultados desde una
    fecha de corte. Si alguna prediccion anterior (o del mismo dia) cambia,
    es que estaba mirando el futuro."""
    corte = resultado.detalle[len(resultado.detalle) // 2]["fecha"]
    envenenados = [
        replace(p, goles_local=9, goles_visitante=0) if p.fecha >= corte else p
        for p in partidos_sinteticos
    ]
    otro = backtest.ejecutar(envenenados, **OPCIONES)

    previas = [f for f in resultado.detalle if f["fecha"] <= corte]
    previas_otro = [f for f in otro.detalle if f["fecha"] <= corte]
    assert len(previas) == len(previas_otro) > 0
    for a, b in zip(previas, previas_otro):
        for clave in ("p_local", "p_empate", "p_visitante", "xg_local", "xg_visitante"):
            assert a[clave] == b[clave]

    # Y lo posterior al corte si tiene que cambiar: si no, el test no prueba nada.
    posteriores = [f for f in resultado.detalle if f["fecha"] > corte]
    posteriores_otro = [f for f in otro.detalle if f["fecha"] > corte]
    assert any(a["p_local"] != b["p_local"] for a, b in zip(posteriores, posteriores_otro))


def test_solo_se_puntua_la_liga_pedida(resultado):
    assert {f["local"][:3] for f in resultado.detalle} <= {"Sup", "Inf"}
    # Los Inf* que aparecen son ascendidos jugando en E0, nunca partidos de E1.
    assert resultado.n_partidos == len(resultado.detalle) == 60
    assert resultado.n_con_cuotas == 60


def test_evaluar_temporadas_recorta_lo_que_se_puntua_no_lo_que_se_entrena(partidos_sinteticos,
                                                                         resultado):
    solo_ultima = backtest.ejecutar(partidos_sinteticos, **OPCIONES,
                                    evaluar_temporadas={"2020/2021"})
    assert {f["temporada"] for f in solo_ultima.detalle} == {"2020/2021"}
    assert len(solo_ultima.detalle) == 30
    # Entrena igual con todo lo anterior: su primer partido ya trae historia.
    assert date.fromisoformat(solo_ultima.detalle[0]["datos_hasta"]).year == 2019


def test_el_detalle_trae_el_mercado_y_probabilidades_validas(resultado):
    for fila in resultado.detalle:
        assert fila["p_local"] + fila["p_empate"] + fila["p_visitante"] == pytest.approx(1.0)
        assert fila["m_local"] + fila["m_empate"] + fila["m_visitante"] == pytest.approx(1.0)
        assert fila["c_local"] + fila["c_empate"] + fila["c_visitante"] == pytest.approx(1.0)
        assert 0 < fila["m_mas_25"] < 1
        assert 0 < fila["p_mas_35"] < fila["p_mas_25"] < fila["p_mas_15"] < 1


def test_sin_partidos_suficientes_avisa(partidos_sinteticos):
    with pytest.raises(ValueError, match="para evaluar"):
        backtest.ejecutar(partidos_sinteticos, **OPCIONES, evaluar_temporadas={"1990/1991"})


def test_repartir_los_reajustes_entre_procesos_no_cambia_ningun_resultado(partidos_sinteticos,
                                                                          resultado):
    en_paralelo = backtest.ejecutar(partidos_sinteticos, **OPCIONES, procesos=2)
    assert en_paralelo.detalle == resultado.detalle


def test_las_fechas_de_reajuste_siguen_la_regla_de_siempre(partidos_sinteticos):
    a_evaluar = [p for p in partidos_sinteticos if p.liga == "E0"][-40:]
    fechas = backtest._fechas_de_ajuste(a_evaluar, 7)
    assert fechas[0] == a_evaluar[0].fecha
    assert all((b - a).days >= 7 for a, b in zip(fechas, fechas[1:]))
    # Entre dos reajustes no se pasa del primer partido que cumple el plazo.
    for a, b in zip(fechas, fechas[1:]):
        previos = [p.fecha for p in a_evaluar if a < p.fecha < b]
        assert all((f - a).days < 7 for f in previos)
