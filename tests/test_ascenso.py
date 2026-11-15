"""Deteccion de recien ascendidos."""

from __future__ import annotations

from datetime import date

from conftest import crear_partido

from futbol.modelo.ascenso import es_ascendido, mapa_ascendidos


def test_detecta_a_cada_ascendido_de_la_liga_sintetica(partidos_sinteticos):
    mapa = mapa_ascendidos(partidos_sinteticos, liga="E0", liga_inferior="E1")
    # La primera temporada no tiene anterior: no se puede saber, no se adivina.
    assert mapa["2018/2019"] == set()
    assert mapa["2019/2020"] == {"Inf0"}
    assert mapa["2020/2021"] == {"Inf1"}
    assert es_ascendido("Inf0", "2019/2020", mapa)
    # Al año siguiente de subir ya no es "recien ascendido".
    assert not es_ascendido("Inf0", "2020/2021", mapa)
    assert not es_ascendido("Sup0", "2019/2020", mapa)
    assert not es_ascendido("Inf0", "1999/2000", mapa)


def _temporada(etiqueta: str, anio: int, liga: str, equipos: list[str], jugado: bool = True):
    goles = (1, 0) if jugado else (None, None)
    return [
        crear_partido(date(anio, 9, 1 + k), a, b, *goles, liga=liga, temporada=etiqueta)
        for k, (a, b) in enumerate((a, b) for a in equipos for b in equipos if a != b)
    ]


def test_un_ascendido_se_detecta_antes_de_jugar_su_primer_partido():
    """En vivo, al arrancar la temporada, el ascendido solo figura en
    partidos pendientes: justo cuando mas falta hace la correccion."""
    partidos = (
        _temporada("2024/2025", 2024, "E0", ["A", "B", "C"])
        + _temporada("2024/2025", 2024, "E1", ["X", "Y", "Z"])
        + _temporada("2025/2026", 2025, "E0", ["A", "B", "X"], jugado=False)
    )
    assert mapa_ascendidos(partidos)["2025/2026"] == {"X"}


def test_un_equipo_que_sube_y_baja_cuenta_cada_vez_que_vuelve_a_subir():
    partidos = (
        _temporada("2020/2021", 2020, "E1", ["X", "Y", "Z"])
        + _temporada("2020/2021", 2020, "E0", ["A", "B", "C"])
        + _temporada("2021/2022", 2021, "E0", ["A", "B", "X"])   # X sube
        + _temporada("2021/2022", 2021, "E1", ["C", "Y", "Z"])
        + _temporada("2022/2023", 2022, "E0", ["A", "B", "C"])   # X baja, C vuelve
        + _temporada("2022/2023", 2022, "E1", ["X", "Y", "Z"])
        + _temporada("2023/2024", 2023, "E0", ["A", "B", "X"])   # X vuelve a subir
    )
    mapa = mapa_ascendidos(partidos)
    assert mapa["2021/2022"] == {"X"}
    assert mapa["2022/2023"] == {"C"}
    assert mapa["2023/2024"] == {"X"}


def test_un_equipo_nuevo_sin_pasado_en_la_liga_inferior_no_es_ascendido():
    """Sin datos de la liga inferior no hay como verificar el ascenso."""
    partidos = (
        _temporada("2020/2021", 2020, "E0", ["A", "B", "C"])
        + _temporada("2021/2022", 2021, "E0", ["A", "B", "Nuevo"])
    )
    assert mapa_ascendidos(partidos)["2021/2022"] == set()
