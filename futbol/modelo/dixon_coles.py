"""Modelo Dixon-Coles (1997) con ponderacion temporal.

Que problema resuelve
---------------------
El enfoque ingenuo ("promedio de goles a favor del local + promedio de goles
en contra del visitante") tiene un fallo grave: NO corrige por la calidad del
rival. Un equipo que acaba de jugar contra los cinco ultimos de la tabla
parece un equipo brutal, y uno que jugo contra los cinco primeros parece
malisimo. Ese sesgo es enorme y no se arregla con promedios.

Dixon-Coles estima a la vez, por maxima verosimilitud, un parametro de ataque
y uno de defensa para CADA equipo, de forma que los goles observados sean lo
mas probables posible. Como todos los equipos aparecen en la misma ecuacion,
la fuerza del rival queda descontada automaticamente.

    goles_local  ~ Poisson(exp(mu + ataque_local  - defensa_visita + ventaja))
    goles_visita ~ Poisson(exp(mu + ataque_visita - defensa_local))

Sobre eso se le anaden tres cosas:

1. Correccion tau para marcadores bajos. Un Poisson doble independiente
   subestima los 0-0 y 1-1 y sobreestima los 1-0 / 0-1. El parametro rho
   corrige exactamente esas cuatro celdas. Se traduce en empates mejor
   calibrados, que es donde mas fallan los modelos caseros.

2. Ponderacion temporal exponencial: peso = exp(-xi * dias_de_antiguedad).
   Un partido de hace un mes informa mas que uno de hace dos anos, pero el de
   hace dos anos sigue informando algo. Con xi = 0.0018 (el valor por
   defecto) un partido pierde la mitad de su peso cada ~385 dias.

3. Regularizacion L2 (ridge). Cumple dos funciones: fija la indeterminacion
   del modelo (se puede sumar una constante a todos los ataques sin cambiar
   nada) y encoge hacia la media a los equipos con pocos partidos: un recien
   ascendido con 3 jornadas no recibe un rating extremo solo por una racha
   corta. Se aplica por separado a la fuerza del equipo (ataque + defensa,
   casi libre) y a su estilo (ataque - defensa, muy encogido): en el backtest
   la diferencia entre ataque y defensa de un equipo resulto ser en buena
   parte ruido (docs/experimentos.md, experimento 2).

5. Poisson bivariado en la prediccion: los goles de los dos equipos tienen una
   covarianza pequena (estimada despues del ajuste) en lugar de la correccion
   tau de marcadores bajos (experimento 8). El rho de la tau sigue estimandose
   porque interviene en el ajuste de los ratings.

4. Correccion de recien ascendidos: un equipo que juega su primera
   temporada de vuelta en la liga superior tiende a rendir peor de lo que
   su rating (basado en la liga inferior) sugiere -- medido empiricamente
   sobre 75 casos historicos (ataque -0.043, defensa -0.063 en escala log).
   Se aplica como ajuste en `predecir()`, no dentro del ajuste MLE -- ver
   `futbol/modelo/ascenso.py` y CORRECCION_ASCENSO en predecir.py.

Referencia: Dixon, M.J. y Coles, S.G. (1997), "Modelling Association Football
Scores and Inefficiencies in the Football Betting Market", Applied Statistics
46(2), 265-280.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
from scipy.optimize import minimize, minimize_scalar
from scipy.special import gammaln
from scipy.stats import norm, poisson

from futbol.fuentes.base import Partido, buscar_equipo

# Factor de olvido temporal, elegido minimizando el RPS del backtest
# walk-forward de Premier League (entrenando con Premier + Championship).
# Se puede recalcular con: python predecir.py optimizar
# El historial de experimentos esta en docs/experimentos.md.
XI_POR_DEFECTO = 0.0018        # semivida ~385 dias
# Encogimiento L2 hacia la media, elegido por backtest en desarrollo
# (docs/experimentos.md, experimentos 2 y 11). Se penaliza por separado la
# FUERZA del equipo (ataque + defensa) y su ESTILO (ataque - defensa): la
# fuerza casi libre y el estilo muy encogido, porque la diferencia entre
# ataque y defensa de un equipo es en buena parte ruido.
REGULARIZACION_POR_DEFECTO = 0.5          # sobre la fuerza
REGULARIZACION_ESTILO_POR_DEFECTO = 16.0  # sobre el estilo
MAX_GOLES = 10
# El modelo "base" original (L2 de 2.0 sobre ataque y defensa por separado,
# correccion tau de Dixon-Coles): es contra lo que se mide todo en
# docs/experimentos.md. DixonColes(**CONFIG_BASE) lo reproduce.
CONFIG_BASE = {"xi": 0.0018, "regularizacion": 2.0, "regularizacion_estilo": None,
               "poisson_bivariado": False}


@dataclass
class Prediccion:
    """Resultado completo de predecir un partido."""

    local: str
    visitante: str
    goles_esperados_local: float
    goles_esperados_visitante: float
    prob_local: float
    prob_empate: float
    prob_visitante: float
    matriz: np.ndarray = field(repr=False)
    partidos_local: int = 0
    partidos_visitante: int = 0
    # Cuando el nombre pedido no coincidia exactamente con el del dataset,
    # aqui queda constancia de con que se emparejo y con cuanta confianza.
    emparejamientos: list[tuple[str, str, float]] = field(default_factory=list)

    # -------------------------------------------------------------- derivados

    @property
    def marcadores_probables(self) -> list[tuple[str, float]]:
        """Los marcadores exactos mas probables, de mayor a menor."""
        planos = [
            (f"{i}-{j}", float(self.matriz[i, j]))
            for i in range(self.matriz.shape[0])
            for j in range(self.matriz.shape[1])
        ]
        planos.sort(key=lambda x: -x[1])
        return planos[:10]

    def prob_mas_de(self, linea: float = 2.5) -> float:
        """Probabilidad de que el total de goles supere la linea."""
        n = self.matriz.shape[0]
        totales = np.add.outer(np.arange(n), np.arange(n))
        return float(self.matriz[totales > linea].sum())

    @property
    def prob_ambos_marcan(self) -> float:
        return float(self.matriz[1:, 1:].sum())

    @property
    def prob_local_o_empate(self) -> float:
        return self.prob_local + self.prob_empate

    @property
    def prob_visitante_o_empate(self) -> float:
        return self.prob_visitante + self.prob_empate

    def prob_handicap_asiatico(self, handicap: float) -> float:
        """Probabilidad de que el local cubra el handicap (ej. -1.5)."""
        n = self.matriz.shape[0]
        dif = np.subtract.outer(np.arange(n), np.arange(n))
        return float(self.matriz[dif + handicap > 0].sum())

    @property
    def cuotas_justas(self) -> tuple[float, float, float]:
        """Cuota decimal sin margen que corresponde a cada probabilidad."""
        return tuple(
            1.0 / p if p > 1e-9 else float("inf")
            for p in (self.prob_local, self.prob_empate, self.prob_visitante)
        )

    @property
    def probs(self) -> np.ndarray:
        return np.array([self.prob_local, self.prob_empate, self.prob_visitante])


@dataclass
class Incertidumbre:
    """Cuanto se mueve una prediccion por la incertidumbre de los parametros.
    Ver `DixonColes.incertidumbre`."""

    nivel: float                                  # p. ej. 0.90
    sd_log_local: float                           # desvio de log(lambda) del local
    sd_log_visitante: float
    lambda_local: tuple[float, float]             # intervalo de la lambda
    lambda_visitante: tuple[float, float]
    prob_local: tuple[float, float]               # intervalo de cada probabilidad 1X2
    prob_empate: tuple[float, float]
    prob_visitante: tuple[float, float]


def _tau(x: np.ndarray, y: np.ndarray, lh: np.ndarray, la: np.ndarray,
         rho: float) -> np.ndarray:
    """Correccion Dixon-Coles para los cuatro marcadores bajos."""
    t = np.ones_like(lh)
    m00 = (x == 0) & (y == 0)
    m01 = (x == 0) & (y == 1)
    m10 = (x == 1) & (y == 0)
    m11 = (x == 1) & (y == 1)
    t[m00] = 1.0 - lh[m00] * la[m00] * rho
    t[m01] = 1.0 + lh[m01] * rho
    t[m10] = 1.0 + la[m10] * rho
    t[m11] = 1.0 - rho
    return t


@dataclass
class _Problema:
    """Los datos de un ajuste, ya convertidos a arreglos.

    Se agrupan en un objeto para poder pasarlos al objetivo (una funcion suelta,
    no una clausura dentro de `ajustar`, para comprobar el gradiente analitico
    contra diferencias finitas en los tests) sin una lista de argumentos que
    crece con cada opcion del modelo.
    """

    n: int                   # equipos
    n_ligas: int
    idx_local: np.ndarray    # equipo local de cada partido
    idx_visit: np.ndarray
    idx_liga: np.ndarray
    gl: np.ndarray           # goles del local y del visitante
    gv: np.ndarray
    peso: np.ndarray         # peso temporal de cada partido
    reg: float               # fuerza del L2 sobre ataque y defensa
    # Si no es None, el L2 se reparte entre la FUERZA del equipo (ataque +
    # defensa, penalizada con `reg`) y su ESTILO (ataque - defensa, con este
    # valor). None = el L2 de siempre sobre ataque y defensa por separado.
    reg_estilo: float | None = None


def _objetivo_y_gradiente(theta: np.ndarray, problema: _Problema) -> tuple[float, np.ndarray]:
    """Menos log-verosimilitud ponderada (mas penalizacion L2) y su gradiente.

    theta = [ataque (n), defensa (n), ventaja de local, rho, mu por liga].
    """
    n, idx_local, idx_visit, idx_liga = (problema.n, problema.idx_local,
                                         problema.idx_visit, problema.idx_liga)
    gl, gv, peso, reg = problema.gl, problema.gv, problema.peso, problema.reg
    ataque = theta[:n]
    defensa = theta[n:2 * n]
    ventaja = theta[2 * n]
    rho = theta[2 * n + 1]
    mu = theta[2 * n + 2:]

    log_lh = mu[idx_liga] + ataque[idx_local] - defensa[idx_visit] + ventaja
    log_la = mu[idx_liga] + ataque[idx_visit] - defensa[idx_local]
    # Los limites de los parametros ya acotan exp() a un rango sano,
    # asi que no hace falta recortar (recortar romperia el gradiente).
    lh = np.exp(log_lh)
    la = np.exp(log_la)

    tau = _tau(gl, gv, lh, la, rho)
    tau = np.maximum(tau, 1e-10)

    ll = peso * (np.log(tau) - lh + gl * log_lh - la + gv * log_la)
    if problema.reg_estilo is None:
        objetivo = -ll.sum() + reg * (np.sum(ataque ** 2) + np.sum(defensa ** 2))
    else:
        fuerza, estilo = ataque + defensa, ataque - defensa
        objetivo = (-ll.sum() + 0.5 * reg * np.sum(fuerza ** 2)
                    + 0.5 * problema.reg_estilo * np.sum(estilo ** 2))

    # --- gradiente analitico ---
    # Derivada de tau respecto a lh, la y rho (solo celdas bajas).
    dtau_dlh = np.zeros_like(lh)
    dtau_dla = np.zeros_like(la)
    dtau_drho = np.zeros_like(lh)
    m00 = (gl == 0) & (gv == 0)
    m01 = (gl == 0) & (gv == 1)
    m10 = (gl == 1) & (gv == 0)
    m11 = (gl == 1) & (gv == 1)
    dtau_dlh[m00] = -la[m00] * rho
    dtau_dla[m00] = -lh[m00] * rho
    dtau_drho[m00] = -lh[m00] * la[m00]
    dtau_dlh[m01] = rho
    dtau_drho[m01] = lh[m01]
    dtau_dla[m10] = rho
    dtau_drho[m10] = la[m10]
    dtau_drho[m11] = -1.0

    # d(loglik)/d(log lambda) para cada partido.
    d_lh = peso * ((gl - lh) + lh * dtau_dlh / tau)
    d_la = peso * ((gv - la) + la * dtau_dla / tau)
    d_rho = float((peso * dtau_drho / tau).sum())

    grad = np.zeros_like(theta)
    # ataque: aparece en +log_lh del local y +log_la del visitante
    np.add.at(grad, idx_local, -d_lh)
    np.add.at(grad, idx_visit, -d_la)
    # defensa: aparece con signo negativo
    np.add.at(grad, n + idx_visit, d_lh)
    np.add.at(grad, n + idx_local, d_la)
    grad[2 * n] = -d_lh.sum()
    grad[2 * n + 1] = -d_rho
    np.add.at(grad, 2 * n + 2 + idx_liga, -(d_lh + d_la))

    if problema.reg_estilo is None:
        grad[:n] += 2 * reg * ataque
        grad[n:2 * n] += 2 * reg * defensa
    else:
        grad[:n] += reg * fuerza + problema.reg_estilo * estilo
        grad[n:2 * n] += reg * fuerza - problema.reg_estilo * estilo

    return float(objetivo), grad


def _pesos_temporales(dias: np.ndarray, xi: float, peso_corto: float = 0.0,
                      xi_corto: float | None = None) -> np.ndarray:
    """Peso de cada partido segun su antiguedad en dias:
    w * exp(-xi_corto * d) + (1 - w) * exp(-xi * d), con w = peso_corto.
    Con w = 0 es el decaimiento de siempre."""
    largo = np.exp(-xi * dias)
    if peso_corto == 0.0:
        return largo
    return peso_corto * np.exp(-xi_corto * dias) + (1.0 - peso_corto) * largo


def _matriz_bivariada(lh: float, la: float, covarianza: float, max_goles: int) -> np.ndarray:
    """Matriz de marcadores del Poisson bivariado con covarianza `covarianza`.

    X = A + C, Y = B + C con A, B, C Poisson independientes de medias
    lh - cov, la - cov y cov: las medias marginales siguen siendo lh y la, pero
    los dos marcadores quedan correlacionados (mas empates y mas goleadas)."""
    cov = min(covarianza, 0.95 * min(lh, la))
    l1, l2 = lh - cov, la - cov
    n = max_goles + 1
    x = np.arange(n)
    base = np.outer(poisson.pmf(x, l1), poisson.pmf(x, l2)) * np.exp(-cov)
    if cov <= 0:
        return base
    # sum_k C(x,k) C(y,k) k! (cov / (l1 l2))^k, termino a termino
    razon = cov / (l1 * l2)
    termino = np.ones((n, n))
    suma = np.ones((n, n))
    xs, ys = np.meshgrid(x, x, indexing="ij")
    for k in range(1, n):
        termino = termino * (xs - k + 1).clip(min=0) * (ys - k + 1).clip(min=0) / k * razon
        suma = suma + termino
    return base * suma


def _log_pmf_bivariada(gl: np.ndarray, gv: np.ndarray, l1: np.ndarray, l2: np.ndarray,
                       cov: np.ndarray) -> np.ndarray:
    """log P(gl, gv) del Poisson bivariado, vectorizado sobre partidos."""
    razon = cov / (l1 * l2)
    termino = np.ones_like(l1)
    suma = np.ones_like(l1)
    for k in range(1, int(min(gl.max(), gv.max())) + 1):
        termino = termino * np.clip(gl - k + 1, 0, None) * np.clip(gv - k + 1, 0, None) / k * razon
        suma = suma + termino
    return (-(l1 + l2 + cov) + gl * np.log(l1) + gv * np.log(l2)
            - gammaln(gl + 1) - gammaln(gv + 1) + np.log(suma))


class DixonColes:
    """Ajusta el modelo sobre una lista de partidos y predice partidos nuevos."""

    def __init__(self, xi: float = XI_POR_DEFECTO,
                 regularizacion: float = REGULARIZACION_POR_DEFECTO,
                 max_goles: int = MAX_GOLES,
                 regularizacion_estilo: float | None = REGULARIZACION_ESTILO_POR_DEFECTO,
                 poisson_bivariado: bool = True,
                 peso_corto: float = 0.0,
                 xi_corto: float | None = None):
        """regularizacion_estilo: si se pasa, `regularizacion` penaliza solo la
        fuerza del equipo (ataque + defensa) y este valor su estilo (ataque -
        defensa). Con el mismo valor en los dos equivale al L2 de siempre sobre
        ataque y defensa; None desactiva la separacion (modelo base).

        poisson_bivariado: en la prediccion, los goles de los dos equipos
        siguen un Poisson bivariado con covarianza constante (estimada despues
        del ajuste principal, con las lambdas ya fijas) en lugar de la
        correccion tau de Dixon-Coles. Las medias de goles no cambian; si los
        marcadores, que quedan algo correlacionados (Karlis y Ntzoufras, 2003).

        peso_corto, xi_corto: ponderacion temporal mixta. El peso de cada
        partido pasa a ser peso_corto * exp(-xi_corto * dias) + (1 - peso_corto)
        * exp(-xi * dias): una parte de memoria corta para seguir la forma
        dentro de la temporada sin perder la larga. Con peso_corto = 0 (por
        defecto) es el modelo de siempre; si es mayor, xi_corto debe ser
        mayor que xi."""
        if not 0.0 <= peso_corto <= 1.0:
            raise ValueError(f"peso_corto ({peso_corto}) debe estar entre 0 y 1.")
        if peso_corto > 0.0 and (xi_corto is None or xi_corto <= xi):
            raise ValueError(f"Con peso_corto > 0, xi_corto ({xi_corto}) debe ser "
                             f"mayor que xi ({xi}).")
        self.peso_corto = peso_corto
        self.xi_corto = xi_corto
        self.poisson_bivariado = poisson_bivariado
        self.covarianza = 0.0
        self.xi = xi
        self.regularizacion = regularizacion
        self.regularizacion_estilo = regularizacion_estilo
        self.max_goles = max_goles

        self.equipos: list[str] = []
        self._indice: dict[str, int] = {}
        self.ligas: list[str] = []
        self._indice_liga: dict[str, int] = {}

        self.ataque: np.ndarray | None = None
        self.defensa: np.ndarray | None = None
        self.ventaja_local: float = 0.0
        self.rho: float = 0.0
        self.mu: np.ndarray | None = None

        self.n_partidos: int = 0
        self.partidos_por_equipo: dict[str, int] = {}
        self.fecha_referencia: date | None = None
        # Fecha del partido mas reciente usado para ajustar. Deja constancia
        # de hasta donde "sabe" el modelo: lo usan el test de fuga de datos
        # del backtest y el registro de predicciones.
        self.ultima_fecha_datos: date | None = None
        self.convergio: bool = False
        self.log_verosimilitud: float = 0.0
        # Datos y parametros del ajuste, para calcular la incertidumbre bajo
        # demanda (ver `incertidumbre`). `liberar_datos` los suelta.
        self._problema: _Problema | None = None
        self._theta: np.ndarray | None = None
        self._covarianza_theta: np.ndarray | None = None

    # ------------------------------------------------------------------ ajuste

    def ajustar(self, partidos: list[Partido],
                referencia: date | None = None) -> "DixonColes":
        """Estima los parametros a partir de los partidos ya jugados."""
        jugados = [p for p in partidos if p.jugado]
        if len(jugados) < 30:
            raise ValueError(
                f"Solo hay {len(jugados)} partidos jugados. Hacen falta al menos 30 "
                f"para ajustar el modelo. Revisa que la base local este cargada "
                f"(python BD_SQLITE/cargar_datos.py)."
            )

        self.ultima_fecha_datos = max(p.fecha for p in jugados)
        self.fecha_referencia = referencia or self.ultima_fecha_datos

        self.equipos = sorted({p.local for p in jugados} | {p.visitante for p in jugados})
        self._indice = {e: i for i, e in enumerate(self.equipos)}
        self.ligas = sorted({p.liga for p in jugados})
        self._indice_liga = {lg: i for i, lg in enumerate(self.ligas)}

        n = len(self.equipos)
        n_ligas = len(self.ligas)
        self.n_partidos = len(jugados)

        idx_local = np.array([self._indice[p.local] for p in jugados])
        idx_visit = np.array([self._indice[p.visitante] for p in jugados])
        idx_liga = np.array([self._indice_liga[p.liga] for p in jugados])
        gl = np.array([p.goles_local for p in jugados], dtype=float)
        gv = np.array([p.goles_visitante for p in jugados], dtype=float)

        dias = np.array([(self.fecha_referencia - p.fecha).days for p in jugados],
                        dtype=float)
        peso = _pesos_temporales(np.maximum(dias, 0.0), self.xi, self.peso_corto,
                                 self.xi_corto)

        self.partidos_por_equipo = {}
        for p in jugados:
            self.partidos_por_equipo[p.local] = self.partidos_por_equipo.get(p.local, 0) + 1
            self.partidos_por_equipo[p.visitante] = self.partidos_por_equipo.get(p.visitante, 0) + 1

        theta0 = np.concatenate([
            np.zeros(n),                                   # ataque
            np.zeros(n),                                   # defensa
            [0.25],                                        # ventaja de local
            [-0.05],                                       # rho
            np.full(n_ligas, np.log(max(gl.mean(), 0.3))),  # nivel de cada liga
        ])
        limites = (
            [(-2.0, 2.0)] * n
            + [(-2.0, 2.0)] * n
            + [(-1.0, 1.5)]      # ventaja de local
            + [(-0.35, 0.35)]    # rho
            + [(-1.5, 2.0)] * n_ligas
        )

        problema = _Problema(n=n, n_ligas=n_ligas, idx_local=idx_local, idx_visit=idx_visit,
                             idx_liga=idx_liga, gl=gl, gv=gv, peso=peso,
                             reg=self.regularizacion, reg_estilo=self.regularizacion_estilo)
        res = minimize(_objetivo_y_gradiente, theta0, jac=True, args=(problema,),
                       method="L-BFGS-B", bounds=limites,
                       options={"maxiter": 2000, "ftol": 1e-10})

        self.ataque = res.x[:n]
        self.defensa = res.x[n:2 * n]
        self.ventaja_local = float(res.x[2 * n])
        self.rho = float(res.x[2 * n + 1])
        self.mu = res.x[2 * n + 2:]
        if self.poisson_bivariado:
            self._ajustar_covarianza(idx_local, idx_visit, idx_liga, gl, gv, peso)
        self._problema = problema
        self._theta = res.x.copy()
        self._covarianza_theta = None
        self.convergio = bool(res.success)
        self.log_verosimilitud = float(-res.fun)
        return self

    def _ajustar_covarianza(self, idx_local, idx_visit, idx_liga, gl, gv, peso) -> None:
        """Covarianza del Poisson bivariado por maxima verosimilitud, con las
        lambdas ya ajustadas, solo sobre los partidos que todavia pesan algo
        (el resto no mueve el resultado y encarece el ajuste)."""
        usar = peso > 0.05
        i, j, k = idx_local[usar], idx_visit[usar], idx_liga[usar]
        x, y, w = gl[usar], gv[usar], peso[usar]
        lh = np.exp(self.mu[k] + self.ataque[i] - self.defensa[j] + self.ventaja_local)
        la = np.exp(self.mu[k] + self.ataque[j] - self.defensa[i])
        tope = 0.95 * np.minimum(lh, la)

        def perdida(cov: float) -> float:
            c = np.minimum(cov, tope)
            return float(-(w * _log_pmf_bivariada(x, y, lh - c, la - c, c)).sum())

        self.covarianza = float(minimize_scalar(perdida, bounds=(1e-6, 0.4), method="bounded").x)

    # --------------------------------------------------------------- prediccion

    def _idx(self, equipo: str) -> int:
        if equipo in self._indice:
            return self._indice[equipo]
        sugerencias = buscar_equipo(equipo, self.equipos, n=5)
        if sugerencias:
            raise KeyError(
                f"'{equipo}' no esta en los datos. Quizas quisiste decir: "
                + ", ".join(f"'{nombre}'" for nombre, _ in sugerencias)
            )
        raise KeyError(f"'{equipo}' no esta en los datos de esta liga.")

    def resolver_equipo(self, consulta: str) -> tuple[str, float]:
        """Convierte un nombre aproximado en el exacto del dataset.

        Devuelve (nombre, confianza). Confianza 1.0 = coincidencia exacta.
        """
        if consulta in self._indice:
            return consulta, 1.0
        candidatos = buscar_equipo(consulta, self.equipos, n=2)
        if not candidatos:
            raise KeyError(
                f"No encuentro ningun equipo parecido a '{consulta}'. "
                f"Corre `python predecir.py equipos` para ver la lista."
            )
        return candidatos[0]

    def lambdas(self, local: str, visitante: str,
                liga: str | None = None) -> tuple[float, float]:
        """Goles esperados de cada equipo (sin convertir a probabilidades)."""
        i, j = self._idx(local), self._idx(visitante)
        if liga and liga in self._indice_liga:
            mu = float(self.mu[self._indice_liga[liga]])
        else:
            mu = float(np.mean(self.mu))
        lh = np.exp(mu + self.ataque[i] - self.defensa[j] + self.ventaja_local)
        la = np.exp(mu + self.ataque[j] - self.defensa[i])
        return float(lh), float(la)

    def _matriz_marcadores(self, lh: float, la: float) -> np.ndarray:
        """Probabilidad de cada marcador exacto dados los goles esperados."""
        n = self.max_goles + 1
        goles = np.arange(n)
        if self.poisson_bivariado:
            matriz = _matriz_bivariada(lh, la, self.covarianza, self.max_goles)
        else:
            pmf_local = poisson.pmf(goles, lh)
            pmf_visit = poisson.pmf(goles, la)
            matriz = np.outer(pmf_local, pmf_visit)

            # Correccion de marcadores bajos.
            matriz[0, 0] *= 1.0 - lh * la * self.rho
            matriz[0, 1] *= 1.0 + lh * self.rho
            matriz[1, 0] *= 1.0 + la * self.rho
            matriz[1, 1] *= 1.0 - self.rho
        matriz = np.maximum(matriz, 0.0)
        return matriz / matriz.sum()

    def predecir(self, local: str, visitante: str, liga: str | None = None,
                 campo_neutral: bool = False, estricto: bool = False,
                 ajuste_local: tuple[float, float] = (0.0, 0.0),
                 ajuste_visitante: tuple[float, float] = (0.0, 0.0)) -> Prediccion:
        """Predice un partido y devuelve la distribucion completa de marcadores.

        estricto=True exige que los nombres coincidan exactamente con los del
        dataset. Lo usa el backtest: ahi un nombre desconocido significa equipo
        sin historico, y emparejarlo por parecido con otro equipo falsearia el
        resultado.

        ajuste_local/ajuste_visitante: (delta_ataque, delta_defensa) sumados
        en escala log al rating de ese equipo antes de calcular los goles
        esperados -- sin tocar el ajuste MLE de theta. Por defecto (0, 0):
        sin efecto. Lo usa la correccion de recien ascendidos (ver
        CORRECCION_ASCENSO en predecir.py y futbol/modelo/ascenso.py).
        """
        if self.ataque is None:
            raise RuntimeError("El modelo no esta ajustado: llama antes a ajustar().")

        emparejamientos: list[tuple[str, str, float]] = []
        if not estricto:
            for consulta, destino in (("local", local), ("visitante", visitante)):
                resuelto, confianza = self.resolver_equipo(destino)
                if resuelto != destino:
                    emparejamientos.append((destino, resuelto, confianza))
                if consulta == "local":
                    local = resuelto
                else:
                    visitante = resuelto
        i, j = self._idx(local), self._idx(visitante)

        if liga and liga in self._indice_liga:
            mu = float(self.mu[self._indice_liga[liga]])
        else:
            mu = float(np.mean(self.mu))

        # En campo neutral (finales a sede unica) la ventaja se reparte a medias
        # entre los dos: se mantiene el nivel de goles, se anula el desnivel.
        if campo_neutral:
            plus_local = plus_visita = self.ventaja_local / 2
        else:
            plus_local, plus_visita = self.ventaja_local, 0.0

        da_i, dd_i = ajuste_local        # delta ataque/defensa del local
        da_j, dd_j = ajuste_visitante    # delta ataque/defensa del visitante
        lh = float(np.exp(mu + (self.ataque[i] + da_i) - (self.defensa[j] + dd_j) + plus_local))
        la = float(np.exp(mu + (self.ataque[j] + da_j) - (self.defensa[i] + dd_i) + plus_visita))

        matriz = self._matriz_marcadores(lh, la)

        return Prediccion(
            local=local,
            visitante=visitante,
            goles_esperados_local=lh,
            goles_esperados_visitante=la,
            prob_local=float(np.tril(matriz, -1).sum()),
            prob_empate=float(np.trace(matriz)),
            prob_visitante=float(np.triu(matriz, 1).sum()),
            matriz=matriz,
            partidos_local=self.partidos_por_equipo.get(local, 0),
            partidos_visitante=self.partidos_por_equipo.get(visitante, 0),
            emparejamientos=emparejamientos,
        )

    # ------------------------------------------------------------ incertidumbre

    def liberar_datos(self) -> None:
        """Suelta los datos del ajuste (el backtest lo hace con cada modelo que
        manda de un proceso a otro: son mucho mas pesados que los parametros)."""
        self._problema = self._theta = self._covarianza_theta = None

    def _covarianza_de_theta(self) -> np.ndarray:
        """Covarianza aproximada de los parametros: inversa del Hessiano del
        objetivo (menos log-verosimilitud ponderada + penalizacion) en el
        optimo, con el Hessiano calculado por diferencias finitas del
        gradiente analitico.

        Es una aproximacion de Laplace y orientativa: los pesos temporales no
        son frecuencias, la penalizacion actua como una priori y los parametros
        pegados a sus limites no son normales. Sirve para ordenar la
        incertidumbre (un equipo con pocos partidos, un recien ascendido), no
        como intervalo exacto."""
        if self._problema is None or self._theta is None:
            raise RuntimeError("El modelo no conserva los datos del ajuste "
                               "(se llamo a liberar_datos() o no esta ajustado).")
        if self._covarianza_theta is None:
            theta, problema, k = self._theta, self._problema, len(self._theta)
            paso = 1e-5
            hessiano = np.empty((k, k))
            for c in range(k):
                e = np.zeros(k)
                e[c] = paso
                hessiano[:, c] = (_objetivo_y_gradiente(theta + e, problema)[1]
                                  - _objetivo_y_gradiente(theta - e, problema)[1]) / (2 * paso)
            hessiano = 0.5 * (hessiano + hessiano.T)
            self._covarianza_theta = np.linalg.pinv(hessiano)
        return self._covarianza_theta

    def incertidumbre(self, local: str, visitante: str, liga: str | None = None,
                      ajuste_local: tuple[float, float] = (0.0, 0.0),
                      ajuste_visitante: tuple[float, float] = (0.0, 0.0),
                      nivel: float = 0.90, muestras: int = 400,
                      semilla: int = 0) -> "Incertidumbre":
        """Cuanto puede moverse la prediccion de un partido por la incertidumbre
        de los parametros: desvio de log(lambda) de cada equipo, intervalo de
        cada lambda y, muestreando los parametros de una normal con esa
        covarianza, intervalo de cada probabilidad 1X2.

        No incluye el azar del propio partido (eso ya esta en las
        probabilidades), solo la incertidumbre sobre los parametros."""
        cov = self._covarianza_de_theta()
        n, n_ligas = self._problema.n, self._problema.n_ligas
        i, j = self._idx(local), self._idx(visitante)
        k = self._indice_liga[liga] if liga and liga in self._indice_liga else None

        def combinacion(ataque: int, defensa: int, con_ventaja: bool) -> np.ndarray:
            c = np.zeros(len(self._theta))
            c[ataque] += 1.0
            c[n + defensa] -= 1.0
            if con_ventaja:
                c[2 * n] += 1.0
            if k is None:                    # promedio de las ligas, como `predecir`
                c[2 * n + 2:2 * n + 2 + n_ligas] += 1.0 / n_ligas
            else:
                c[2 * n + 2 + k] += 1.0
            return c

        c_local = combinacion(i, j, True)
        c_visita = combinacion(j, i, False)
        C = np.vstack([c_local, c_visita])
        cov_log = C @ cov @ C.T                         # covarianza de (log lh, log la)
        lh, la = self.lambdas(local, visitante, liga)
        lh *= float(np.exp(ajuste_local[0] - ajuste_visitante[1]))
        la *= float(np.exp(ajuste_visitante[0] - ajuste_local[1]))

        z = float(norm.ppf(0.5 + nivel / 2))
        sd = np.sqrt(np.maximum(np.diag(cov_log), 0.0))
        rng = np.random.default_rng(semilla)
        log_l = rng.multivariate_normal(np.log([lh, la]), cov_log, size=muestras,
                                        check_valid="ignore")
        probs = np.array([self._probs_1x2(np.exp(a), np.exp(b)) for a, b in log_l])
        bajo, alto = np.quantile(probs, [0.5 - nivel / 2, 0.5 + nivel / 2], axis=0)
        return Incertidumbre(
            nivel=nivel, sd_log_local=float(sd[0]), sd_log_visitante=float(sd[1]),
            lambda_local=(lh * float(np.exp(-z * sd[0])), lh * float(np.exp(z * sd[0]))),
            lambda_visitante=(la * float(np.exp(-z * sd[1])), la * float(np.exp(z * sd[1]))),
            prob_local=(float(bajo[0]), float(alto[0])),
            prob_empate=(float(bajo[1]), float(alto[1])),
            prob_visitante=(float(bajo[2]), float(alto[2])),
        )

    def _probs_1x2(self, lh: float, la: float) -> np.ndarray:
        m = self._matriz_marcadores(lh, la)
        return np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])

    # ------------------------------------------------------------------ ratings

    def ratings(self) -> list[dict]:
        """Fuerza estimada de cada equipo, ordenada de mejor a peor.

        `general` = ataque + defensa, en escala logaritmica. La diferencia entre
        dos equipos es directamente interpretable: +0.7 significa que el primero
        marca aproximadamente el doble de goles contra el mismo rival.
        """
        if self.ataque is None:
            raise RuntimeError("El modelo no esta ajustado.")
        filas = [
            {
                "equipo": equipo,
                "ataque": float(self.ataque[i]),
                "defensa": float(self.defensa[i]),
                "general": float(self.ataque[i] + self.defensa[i]),
                "partidos": self.partidos_por_equipo.get(equipo, 0),
            }
            for i, equipo in enumerate(self.equipos)
        ]
        filas.sort(key=lambda f: -f["general"])
        for posicion, fila in enumerate(filas, 1):
            fila["puesto"] = posicion
        return filas

    def hiperparametros(self) -> dict:
        """Lo que define a este modelo (para registrar con que version se predijo)."""
        # Siempre se listan las opciones de estructura: el valor por defecto
        # cambio entre versiones del modelo y la version tiene que decir cual es.
        hiper = {"xi": self.xi, "reg": self.regularizacion,
                 "reg_estilo": self.regularizacion_estilo,
                 "poisson_bivariado": self.poisson_bivariado}
        if self.peso_corto > 0.0:          # solo si esta activa
            hiper.update(peso_corto=self.peso_corto, xi_corto=self.xi_corto)
        return hiper

    def resumen(self) -> str:
        semivida = np.log(2) / self.xi if self.xi > 0 else float("inf")
        return (
            f"Dixon-Coles ajustado sobre {self.n_partidos} partidos, "
            f"{len(self.equipos)} equipos, {len(self.ligas)} liga(s).\n"
            f"  ventaja de local : {self.ventaja_local:+.3f} log-goles "
            f"(x{np.exp(self.ventaja_local):.2f} de goles esperados)\n"
            f"  rho (empates)    : {self.rho:+.3f}\n"
            f"  semivida temporal: {semivida:.0f} dias\n"
            f"  convergencia     : {'ok' if self.convergio else 'NO convergio del todo'}"
        )
