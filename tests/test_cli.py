"""La CLI de siempre sigue aceptando los mismos comandos y opciones."""

from __future__ import annotations

import pytest

import predecir
from futbol.modelo.dixon_coles import REGULARIZACION_POR_DEFECTO, XI_POR_DEFECTO


@pytest.fixture(scope="module")
def parser():
    return predecir.construir_parser()


@pytest.mark.parametrize("argumentos", [
    ["equipos"],
    ["partido", "--local", "Arsenal", "--visitante", "Chelsea"],
    ["partido", "--local", "Arsenal", "--visitante", "Chelsea", "--neutral", "--json",
     "--cuotas", "1.95", "3.90", "3.60", "--xi", "0.002", "--regularizacion", "3"],
    ["ratings"],
    ["ratings", "--xi", "0.001"],
    ["proximos"],
    ["backtest"],
    ["backtest", "--dias-minimos", "500", "--refit", "14", "--umbral-ev", "0.03"],
    ["optimizar", "--dias-minimos", "400", "--refit", "14"],
])
def test_los_comandos_existentes_se_siguen_aceptando(parser, argumentos):
    args = parser.parse_args(argumentos)
    assert callable(args.func)


def test_los_valores_por_defecto_no_cambiaron(parser):
    args = parser.parse_args(["backtest"])
    assert (args.xi, args.regularizacion) == (XI_POR_DEFECTO, REGULARIZACION_POR_DEFECTO)
    assert (args.dias_minimos, args.refit, args.umbral_ev) == (400, 7, 0.05)
    # Lo nuevo es opcional: sin pedirlo, el backtest se comporta como antes.
    assert args.protocolo is None and args.guardar is None and args.comparar is None


def test_el_holdout_exige_confirmacion_explicita(parser, capsys):
    args = parser.parse_args(["backtest", "--protocolo", "holdout"])
    with pytest.raises(SystemExit) as salida:
        args.func(args)
    assert salida.value.code == 2
    assert "UNA sola vez" in capsys.readouterr().out


def test_un_comando_desconocido_se_rechaza(parser):
    with pytest.raises(SystemExit):
        parser.parse_args(["apostar"])


def test_las_opciones_experimentales_se_interpretan_como_numeros_o_texto():
    assert predecir._parsear_opciones(None) == {}
    assert predecir._parsear_opciones(["a=2", "b=0.5", "c=None", "d=True", "e=hola"]) == {
        "a": 2, "b": 0.5, "c": None, "d": True, "e": "hola"}
    with pytest.raises(ValueError):
        predecir._parsear_opciones(["sin_igual"])


def test_detalle_es_opcional_en_partido_y_proximos(parser):
    assert parser.parse_args(["partido", "--local", "A", "--visitante", "B"]).detalle is False
    assert parser.parse_args(["partido", "--local", "A", "--visitante", "B", "--detalle"]).detalle
    assert parser.parse_args(["proximos", "--detalle"]).detalle
    assert parser.parse_args(["proximos"]).detalle is False


def test_all_es_un_atajo_de_la_proxima_jornada(parser):
    args = parser.parse_args(predecir.traducir_atajos(["--all"]))
    assert args.func is predecir.cmd_proximos and args.jornada
    args = parser.parse_args(predecir.traducir_atajos(["--all", "--registrar"]))
    assert args.jornada and args.registrar
    assert parser.parse_args(["proximos"]).jornada is False


def test_all_sin_fecha_cargada_lo_avisa(monkeypatch, capsys):
    monkeypatch.setattr(predecir.bd_local, "cargar_proximos", lambda: [])
    args = predecir.construir_parser().parse_args(predecir.traducir_atajos(["--all"]))
    args.func(args)
    assert "No hay siguiente fecha cargada" in capsys.readouterr().out
