"""Datos sinteticos compartidos por los tests.

Ningun test toca la base real ni la red: todo sale de una liga inventada,
pequena y determinista (semilla fija), para que la suite corra en segundos y
de siempre el mismo resultado.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[1]
# predecir.py y los scripts de BD_SQLITE/ y scripts/ no son un paquete: se importan por ruta.
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "BD_SQLITE"))
sys.path.insert(0, str(RAIZ / "scripts"))

from futbol.fuentes.base import Partido  # noqa: E402


def crear_partido(fecha: date, local: str, visitante: str, goles_local, goles_visitante,
                  liga: str = "E0", temporada: str = "2020/2021", **extra) -> Partido:
    return Partido(fecha=fecha, liga=liga, liga_nombre=liga, temporada=temporada,
                   local=local, visitante=visitante,
                   goles_local=goles_local, goles_visitante=goles_visitante, **extra)


def liga_sintetica(n_temporadas: int = 3, semilla: int = 7) -> list[Partido]:
    """Dos divisiones de 6 equipos, ida y vuelta, una jornada por semana.

    Cada temporada el ultimo de E0 baja y el primero de E1 sube (por orden
    de fuerza real, no por resultados: solo importa que haya movimiento).
    Los goles salen de un Poisson con la fuerza real de cada equipo, y todos
    los partidos traen cuotas 1x2.
    """
    rng = np.random.default_rng(semilla)
    fuerza = {f"Sup{i}": 0.30 - 0.10 * i for i in range(6)}
    fuerza.update({f"Inf{i}": -0.20 - 0.08 * i for i in range(6)})
    divisiones = {"E0": [f"Sup{i}" for i in range(6)], "E1": [f"Inf{i}" for i in range(6)]}

    partidos: list[Partido] = []
    for t in range(n_temporadas):
        temporada = f"{2018 + t}/{2019 + t}"
        inicio = date(2018 + t, 8, 10)
        for liga, equipos in divisiones.items():
            cruces = [(a, b) for a in equipos for b in equipos if a != b]
            orden = rng.permutation(len(cruces))
            for k, indice in enumerate(orden):
                local, visitante = cruces[indice]
                fecha = inicio + timedelta(days=7 * (k // 3) + (0 if liga == "E0" else 1))
                lh = np.exp(0.25 + fuerza[local] - fuerza[visitante] + 0.25)
                la = np.exp(0.25 + fuerza[visitante] - fuerza[local])
                partidos.append(crear_partido(
                    fecha, local, visitante, int(rng.poisson(lh)), int(rng.poisson(la)),
                    liga=liga, temporada=temporada,
                    cuota_local=2.10, cuota_empate=3.40, cuota_visitante=3.60,
                    cuota_cierre_local=2.05, cuota_cierre_empate=3.45, cuota_cierre_visitante=3.75,
                    cuota_mas_25=1.90, cuota_menos_25=1.95))
        # Ascenso y descenso para la temporada siguiente.
        baja, sube = divisiones["E0"][-1], divisiones["E1"][0]
        divisiones["E0"] = divisiones["E0"][:-1] + [sube]
        divisiones["E1"] = divisiones["E1"][1:] + [baja]

    return sorted(partidos, key=lambda p: p.fecha)


@pytest.fixture(scope="session")
def partidos_sinteticos() -> list[Partido]:
    return liga_sintetica()
