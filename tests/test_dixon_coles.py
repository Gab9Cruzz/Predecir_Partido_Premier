"""El modelo: gradiente analitico y coherencia de la prediccion."""

from __future__ import annotations

import numpy as np
import pytest

from futbol.modelo.dixon_coles import (
    DixonColes,
    _matriz_bivariada,
    _objetivo_y_gradiente,
    _pesos_temporales,
    _Problema,
)


def _datos_del_objetivo(partidos, xi: float = 0.0018):
    """Los mismos arreglos que arma DixonColes.ajustar() antes de optimizar."""
    equipos = sorted({p.local for p in partidos} | {p.visitante for p in partidos})
    ligas = sorted({p.liga for p in partidos})
    indice = {e: i for i, e in enumerate(equipos)}
    indice_liga = {lg: i for i, lg in enumerate(ligas)}
    referencia = max(p.fecha for p in partidos)
    dias = np.array([(referencia - p.fecha).days for p in partidos], dtype=float)
    return _Problema(
        n=len(equipos), n_ligas=len(ligas),
        idx_local=np.array([indice[p.local] for p in partidos]),
        idx_visit=np.array([indice[p.visitante] for p in partidos]),
        idx_liga=np.array([indice_liga[p.liga] for p in partidos]),
        gl=np.array([p.goles_local for p in partidos], dtype=float),
        gv=np.array([p.goles_visitante for p in partidos], dtype=float),
        peso=np.exp(-xi * dias), reg=2.0,
    )


@pytest.mark.parametrize("rho, reg_estilo", [(-0.12, None), (0.0, None), (0.08, None),
                                             (-0.05, 0.7), (-0.05, 9.0)])
def test_gradiente_analitico_coincide_con_diferencias_finitas(partidos_sinteticos, rho,
                                                              reg_estilo):
    problema = _datos_del_objetivo(partidos_sinteticos)
    problema.reg_estilo = reg_estilo
    n, n_ligas = problema.n, problema.n_ligas
    rng = np.random.default_rng(3)
    theta = np.concatenate([
        rng.normal(0, 0.3, n), rng.normal(0, 0.3, n), [0.22], [rho],
        rng.normal(0.15, 0.05, n_ligas),
    ])
    _, analitico = _objetivo_y_gradiente(theta, problema)

    h = 1e-6
    numerico = np.empty_like(theta)
    for k in range(theta.size):
        paso = np.zeros_like(theta)
        paso[k] = h
        numerico[k] = (_objetivo_y_gradiente(theta + paso, problema)[0]
                       - _objetivo_y_gradiente(theta - paso, problema)[0]) / (2 * h)

    np.testing.assert_allclose(analitico, numerico, rtol=1e-5, atol=1e-5)


@pytest.fixture(scope="module")
def modelo(partidos_sinteticos):
    return DixonColes().ajustar(partidos_sinteticos)


def test_el_ajuste_converge_y_ordena_bien_a_los_equipos(modelo):
    assert modelo.convergio
    fuerza = {f["equipo"]: f["general"] for f in modelo.ratings()}
    # Sup0 es el mejor equipo de la liga sintetica y Sup4 uno de los peores de E0.
    assert fuerza["Sup0"] > fuerza["Sup4"]
    assert modelo.ventaja_local > 0


def test_la_matriz_de_marcadores_suma_uno(modelo):
    pred = modelo.predecir("Sup0", "Sup3", liga="E0", estricto=True)
    assert pred.matriz.shape == (modelo.max_goles + 1, modelo.max_goles + 1)
    assert (pred.matriz >= 0).all()
    assert pred.matriz.sum() == pytest.approx(1.0, abs=1e-12)
    assert pred.prob_local + pred.prob_empate + pred.prob_visitante == pytest.approx(1.0, abs=1e-12)


def test_los_mercados_derivados_son_coherentes(modelo):
    pred = modelo.predecir("Sup1", "Sup2", liga="E0", estricto=True)
    assert pred.prob_mas_de(1.5) >= pred.prob_mas_de(2.5) >= pred.prob_mas_de(3.5)
    assert pred.prob_local_o_empate == pytest.approx(pred.prob_local + pred.prob_empate)
    assert 0 < pred.prob_ambos_marcan < 1
    # Ganar por dos o mas es mas dificil que ganar.
    assert pred.prob_handicap_asiatico(-1.5) < pred.prob_local
    assert sum(p for _, p in pred.marcadores_probables) <= 1.0
    assert pred.marcadores_probables[0][1] >= pred.marcadores_probables[1][1]
    for prob, cuota in zip(pred.probs, pred.cuotas_justas):
        assert prob * cuota == pytest.approx(1.0)


def test_campo_neutral_quita_el_desnivel_de_local(modelo):
    normal = modelo.predecir("Sup1", "Sup2", liga="E0", estricto=True)
    neutral = modelo.predecir("Sup1", "Sup2", liga="E0", estricto=True, campo_neutral=True)
    assert neutral.prob_local < normal.prob_local
    assert neutral.goles_esperados_visitante > normal.goles_esperados_visitante


def test_el_ajuste_de_ascenso_baja_los_goles_esperados_del_equipo(modelo):
    base = modelo.predecir("Sup1", "Sup2", liga="E0", estricto=True)
    corregido = modelo.predecir("Sup1", "Sup2", liga="E0", estricto=True,
                                ajuste_local=(-0.043, -0.063))
    assert corregido.goles_esperados_local == pytest.approx(
        base.goles_esperados_local * np.exp(-0.043))
    assert corregido.goles_esperados_visitante == pytest.approx(
        base.goles_esperados_visitante * np.exp(0.063))


def test_estricto_no_empareja_nombres_parecidos(modelo):
    with pytest.raises(KeyError):
        modelo.predecir("Sup", "Sup2", liga="E0", estricto=True)


def test_recuerda_hasta_que_fecha_llegan_sus_datos(partidos_sinteticos):
    corte = partidos_sinteticos[80].fecha
    previos = [p for p in partidos_sinteticos if p.fecha < corte]
    modelo = DixonColes().ajustar(previos, referencia=corte)
    assert modelo.ultima_fecha_datos == max(p.fecha for p in previos)
    assert modelo.ultima_fecha_datos < corte


def test_con_pocos_partidos_no_ajusta(partidos_sinteticos):
    with pytest.raises(ValueError, match="al menos 30"):
        DixonColes().ajustar(partidos_sinteticos[:10])


def test_regularizacion_separada_con_el_mismo_valor_es_el_modelo_base(partidos_sinteticos):
    base = DixonColes(regularizacion=2.0, regularizacion_estilo=None).ajustar(partidos_sinteticos)
    igual = DixonColes(regularizacion=2.0, regularizacion_estilo=2.0).ajustar(partidos_sinteticos)
    np.testing.assert_allclose(igual.ataque, base.ataque, atol=1e-4)
    np.testing.assert_allclose(igual.defensa, base.defensa, atol=1e-4)
    assert igual.ventaja_local == pytest.approx(base.ventaja_local, abs=1e-4)


def test_penalizar_mas_el_estilo_lo_encoge_sin_tocar_la_fuerza(partidos_sinteticos):
    suave = DixonColes(regularizacion=0.5, regularizacion_estilo=0.5).ajustar(partidos_sinteticos)
    duro = DixonColes(regularizacion=0.5, regularizacion_estilo=50.0).ajustar(partidos_sinteticos)
    estilo = lambda m: np.abs(m.ataque - m.defensa)           # noqa: E731
    fuerza = lambda m: np.abs(m.ataque + m.defensa)           # noqa: E731
    assert estilo(duro).mean() < 0.3 * estilo(suave).mean()
    assert fuerza(duro).mean() > 0.8 * fuerza(suave).mean()
    assert duro.hiperparametros()["reg_estilo"] == 50.0


# ------------------------------------------------------------ Poisson bivariado

def test_la_covarianza_cero_es_dos_poisson_independientes():
    from scipy.stats import poisson as pois
    m = _matriz_bivariada(1.4, 1.1, 0.0, 10)
    np.testing.assert_allclose(m, np.outer(pois.pmf(np.arange(11), 1.4), pois.pmf(np.arange(11), 1.1)))


def test_el_poisson_bivariado_conserva_las_medias_y_agrega_empates():
    independiente = _matriz_bivariada(1.4, 1.1, 0.0, 12)
    bivariada = _matriz_bivariada(1.4, 1.1, 0.25, 12)
    assert bivariada.sum() == pytest.approx(1.0, abs=1e-6)
    goles = np.arange(13)
    assert (bivariada.sum(axis=1) @ goles) == pytest.approx(1.4, abs=1e-4)
    assert (bivariada.sum(axis=0) @ goles) == pytest.approx(1.1, abs=1e-4)
    assert np.trace(bivariada) > np.trace(independiente)


def test_la_covarianza_se_recupera_de_datos_bivariados():
    """Goles generados con una covarianza conocida: el modelo la encuentra."""
    from datetime import date, timedelta

    from conftest import crear_partido
    rng = np.random.default_rng(4)
    equipos = [f"E{i}" for i in range(8)]
    partidos = []
    for k in range(6000):
        a, b = rng.choice(8, size=2, replace=False)
        comun = rng.poisson(0.25)
        partidos.append(crear_partido(date(2018, 8, 1) + timedelta(days=k // 6), equipos[a],
                                      equipos[b], int(rng.poisson(1.15) + comun),
                                      int(rng.poisson(0.85) + comun)))
    modelo = DixonColes(xi=0.0, poisson_bivariado=True).ajustar(partidos)
    assert modelo.covarianza == pytest.approx(0.25, abs=0.06)
    assert modelo.hiperparametros()["poisson_bivariado"] is True
    base = DixonColes(xi=0.0).ajustar(partidos)
    assert modelo.predecir("E0", "E1", estricto=True).prob_empate > \
        base.predecir("E0", "E1", estricto=True).prob_empate - 0.005


def test_el_modelo_bivariado_da_matrices_validas_y_el_base_no_cambia(partidos_sinteticos):
    modelo = DixonColes(poisson_bivariado=True).ajustar(partidos_sinteticos)
    pred = modelo.predecir("Sup0", "Sup3", liga="E0", estricto=True)
    assert pred.matriz.sum() == pytest.approx(1.0, abs=1e-12) and (pred.matriz >= 0).all()
    assert 0 < modelo.covarianza < 0.4
    assert DixonColes(poisson_bivariado=False).ajustar(partidos_sinteticos).covarianza == 0.0


# ------------------------------------------------------------------ incertidumbre

def test_la_incertidumbre_es_coherente_y_reproducible(partidos_sinteticos):
    modelo = DixonColes().ajustar(partidos_sinteticos)
    inc = modelo.incertidumbre("Sup0", "Sup3", liga="E0")
    pred = modelo.predecir("Sup0", "Sup3", liga="E0", estricto=True)
    assert inc.sd_log_local > 0 and inc.sd_log_visitante > 0
    assert inc.lambda_local[0] < pred.goles_esperados_local < inc.lambda_local[1]
    assert inc.lambda_visitante[0] < pred.goles_esperados_visitante < inc.lambda_visitante[1]
    for (bajo, alto), valor in ((inc.prob_local, pred.prob_local), (inc.prob_empate, pred.prob_empate),
                                (inc.prob_visitante, pred.prob_visitante)):
        assert 0 < bajo < alto < 1
        assert bajo - 0.02 < valor < alto + 0.02
    assert modelo.incertidumbre("Sup0", "Sup3", liga="E0") == inc          # misma semilla


def test_con_mas_datos_hay_menos_incertidumbre(partidos_sinteticos):
    poco = DixonColes().ajustar(partidos_sinteticos[:140])
    mucho = DixonColes().ajustar(partidos_sinteticos)
    a = poco.incertidumbre("Sup0", "Sup1", liga="E0")
    b = mucho.incertidumbre("Sup0", "Sup1", liga="E0")
    assert b.sd_log_local < a.sd_log_local and b.sd_log_visitante < a.sd_log_visitante
    assert (b.prob_local[1] - b.prob_local[0]) < (a.prob_local[1] - a.prob_local[0])


def test_un_intervalo_mas_ancho_con_mayor_nivel(partidos_sinteticos):
    modelo = DixonColes().ajustar(partidos_sinteticos)
    estrecho = modelo.incertidumbre("Sup0", "Sup3", liga="E0", nivel=0.5)
    ancho = modelo.incertidumbre("Sup0", "Sup3", liga="E0", nivel=0.95)
    assert ancho.lambda_local[1] - ancho.lambda_local[0] > estrecho.lambda_local[1] - estrecho.lambda_local[0]


def test_la_covarianza_de_los_parametros_es_simetrica_y_positiva(partidos_sinteticos):
    modelo = DixonColes().ajustar(partidos_sinteticos)
    cov = modelo._covarianza_de_theta()
    np.testing.assert_allclose(cov, cov.T, atol=1e-9)
    assert np.linalg.eigvalsh(cov).min() > -1e-9


def test_sin_los_datos_no_se_puede_calcular_la_incertidumbre(partidos_sinteticos):
    modelo = DixonColes().ajustar(partidos_sinteticos)
    modelo.liberar_datos()
    with pytest.raises(RuntimeError, match="no conserva los datos"):
        modelo.incertidumbre("Sup0", "Sup3", liga="E0")
    assert modelo.predecir("Sup0", "Sup3", liga="E0", estricto=True).prob_local > 0   # lo demas sigue


# -------------------------------------------------------- configuracion por defecto

def test_el_modelo_por_defecto_es_la_configuracion_final():
    from futbol.modelo.dixon_coles import (
        CONFIG_BASE,
        REGULARIZACION_ESTILO_POR_DEFECTO,
        REGULARIZACION_POR_DEFECTO,
    )
    assert DixonColes().hiperparametros() == {"xi": 0.0018, "reg": REGULARIZACION_POR_DEFECTO,
                                              "reg_estilo": REGULARIZACION_ESTILO_POR_DEFECTO,
                                              "poisson_bivariado": True}
    assert (REGULARIZACION_POR_DEFECTO, REGULARIZACION_ESTILO_POR_DEFECTO) == (0.5, 16.0)
    # El modelo base original sigue reproducible, y es otro.
    base = DixonColes(**CONFIG_BASE)
    assert base.hiperparametros() == {"xi": 0.0018, "reg": 2.0, "reg_estilo": None,
                                      "poisson_bivariado": False}


def test_el_modelo_base_conserva_el_comportamiento_original(partidos_sinteticos):
    from futbol.modelo.dixon_coles import CONFIG_BASE
    base = DixonColes(**CONFIG_BASE).ajustar(partidos_sinteticos)
    assert base.covarianza == 0.0
    pred = base.predecir("Sup0", "Sup3", liga="E0", estricto=True)
    # Con tau y L2 clasico, el 0-0 y el 1-1 tienen la correccion de Dixon-Coles.
    independiente = np.outer(*(np.exp(-l) * l ** np.arange(11) / np.cumprod([1, *range(1, 11)])
                               for l in (pred.goles_esperados_local, pred.goles_esperados_visitante)))
    assert not np.allclose(pred.matriz[:2, :2] / pred.matriz.sum(), independiente[:2, :2])


# --------------------------------------------- ponderacion temporal mixta (T-C2)

def _probs(modelo):
    return np.array([modelo.predecir(local, visita, liga=liga, estricto=True).probs
                     for local, visita, liga in [("Sup0", "Sup3", "E0"), ("Inf1", "Inf4", "E1"),
                                                 ("Sup2", "Sup5", None)]])


def test_peso_mixto_con_w_cero_es_el_modelo_actual(partidos_sinteticos):
    actual = DixonColes().ajustar(partidos_sinteticos)
    mixto = DixonColes(peso_corto=0.0, xi_corto=0.012).ajustar(partidos_sinteticos)
    np.testing.assert_allclose(_probs(mixto), _probs(actual), rtol=0, atol=1e-12)
    assert mixto.hiperparametros() == actual.hiperparametros()
    # Activo, si cambia el modelo y su configuracion registrada.
    activo = DixonColes(peso_corto=0.5, xi_corto=0.012).ajustar(partidos_sinteticos)
    assert activo.convergio
    assert np.max(np.abs(_probs(activo) - _probs(actual))) > 1e-4
    assert activo.hiperparametros()["peso_corto"] == 0.5


@pytest.mark.parametrize("w", [0.0, 0.1, 0.5, 1.0])
def test_peso_mixto_con_xi_iguales_es_el_modelo_actual(w):
    # El constructor no admite xi_corto == xi con w > 0 (no aporta nada);
    # se comprueba sobre la funcion de pesos que usa el ajuste.
    dias = np.array([0.0, 1.0, 30.0, 400.0, 2000.0])
    np.testing.assert_allclose(_pesos_temporales(dias, 0.0018, w, 0.0018),
                               np.exp(-0.0018 * dias), rtol=1e-14, atol=0)


@pytest.mark.parametrize("w, xi_corto", [(0.1, 0.006), (0.5, 0.025), (1.0, 0.012)])
def test_gradiente_con_pesos_mixtos_coincide_con_diferencias_finitas(partidos_sinteticos, w,
                                                                    xi_corto):
    problema = _datos_del_objetivo(partidos_sinteticos)
    dias = -np.log(problema.peso) / 0.0018
    problema.peso = _pesos_temporales(dias, 0.0018, w, xi_corto)
    n, n_ligas = problema.n, problema.n_ligas
    rng = np.random.default_rng(3)
    theta = np.concatenate([
        rng.normal(0, 0.3, n), rng.normal(0, 0.3, n), [0.22], [-0.08],
        rng.normal(0.15, 0.05, n_ligas),
    ])
    _, analitico = _objetivo_y_gradiente(theta, problema)

    h = 1e-6
    numerico = np.empty_like(theta)
    for k in range(theta.size):
        paso = np.zeros_like(theta)
        paso[k] = h
        numerico[k] = (_objetivo_y_gradiente(theta + paso, problema)[0]
                       - _objetivo_y_gradiente(theta - paso, problema)[0]) / (2 * h)

    np.testing.assert_allclose(analitico, numerico, rtol=1e-5, atol=1e-5)


def test_xi_corto_invalido_falla():
    with pytest.raises(ValueError, match="xi_corto"):
        DixonColes(xi=0.0018, peso_corto=0.25)
    with pytest.raises(ValueError, match="xi_corto"):
        DixonColes(xi=0.0018, peso_corto=0.25, xi_corto=0.001)
    with pytest.raises(ValueError, match="xi_corto"):
        DixonColes(xi=0.0018, peso_corto=0.25, xi_corto=0.0018)
    with pytest.raises(ValueError, match="peso_corto"):
        DixonColes(peso_corto=1.5, xi_corto=0.012)
    with pytest.raises(ValueError, match="peso_corto"):
        DixonColes(peso_corto=-0.1, xi_corto=0.012)
