# Predecir Partido Premier

Predice resultados de la **Premier League** con un modelo **Dixon–Coles**
ajustado por máxima verosimilitud, sobre una base de datos local en SQLite
(Premier League + Championship, de 2000/01 a la temporada en curso).

```bash
python BD_SQLITE/actualizar_resultados.py   # trae resultados y calendario
python predecir.py --all                    # predice toda la próxima fecha
```

```
python predecir.py partido --local Arsenal --visitante Chelsea

====================================================================
  Arsenal  vs  Chelsea
====================================================================

Goles esperados : 1.95 - 0.86
Marcador top    : 1-0 (11.8%)
Top 3           : 1-0 11.8%   2-0 11.5%   1-1 10.1%   (juntos 33.3%: el resto del reparto es muy plano)
Goles totales   : 0: 6%   1: 17%   2: 24%   3: 22%   4: 16%   5+: 15%

Resultado                probabilidad   cuota justa
----------------------------------------------------
Gana Arsenal             62.9%      1.59  #####################
Empate                   21.2%      4.71  #######
Gana Chelsea             15.8%      6.31  #####
```

Más abajo la salida sigue con otros mercados (doble oportunidad, más/menos
goles, ambos marcan, hándicap) y los marcadores más probables.

**Antes de usarlo:** no le gana al mercado de apuestas (ver §6 y §7).

---

## 1. Instalación y primera carga

```bash
pip install -r requirements.txt
python BD_SQLITE/init_db.py                # una vez: crea el esquema
python BD_SQLITE/cargar_datos.py           # una vez: histórico completo (tarda: 27 temporadas x 2 ligas)
python -m pytest                           # opcional: tests, sin red ni base real
```

`numpy` y `scipy` para el modelo; `requests` y `pandas` para los scripts de
`BD_SQLITE/`; `pytest` solo para los tests. Sin API keys, sin `.env`, sin
cuentas.

---

## 2. Uso de cada jornada

```bash
python BD_SQLITE/actualizar_resultados.py   # 1. resultados recientes y calendario con cuotas
python predecir.py --all                    # 2. predice la próxima fecha y la guarda
python predecir.py evaluar                  # 3. después: métricas en vivo contra el mercado
```

### Próxima fecha: `--all`

`python predecir.py --all` predice todos los partidos de la próxima fecha
(jornada). Es un atajo de `proximos --jornada` y acepta las mismas opciones
(`--registrar`, `--no-registrar`, `--detalle`).

**Registra por defecto** (decisión D-02 de `docs/DECISIONS.md`): `--all` guarda
las predicciones salvo que se pase `--no-registrar`, o que el árbol de git
tenga cambios sin commitear (versión `+sucio`, de desarrollo): en ese caso no
registra y lo avisa; con `--registrar` explícito, sí. Cuando no registra,
avisa si quedan partidos de la fecha sin registrar con la versión actual.
`proximos` sin `--jornada` solo registra con `--registrar`, como antes.

**Registra dos configuraciones** (D-05): la actual, que es la que se muestra, y
la candidata congelada en `datos/configuraciones.json`. `evaluar` las compara
en los partidos que tienen las dos y avisa mientras sean menos de 100. No hay
que cambiar ese archivo a mitad de temporada: cada cambio empieza la cuenta de
cero.

Después de la tabla resumen, imprime para cada partido el mismo detalle que
`partido`: goles esperados, marcadores, otros mercados (doble oportunidad,
más/menos goles, ambos marcan, hándicap) y, si hay cuotas, la comparación
modelo vs mercado. Ojo: ese detalle usa las probabilidades del **modelo**; la
tabla muestra las del mercado. Con `--resumen` sale solo la tabla.

La base no guarda el número de jornada, así que se deduce: desde el primer
partido de hoy en adelante, se suman partidos mientras ningún equipo repita y
no pasen más de 4 días. Los aplazados con fecha pasada no cuentan. Si no hay
partidos cargados, responde **"No hay siguiente fecha cargada"**: hay que
correr antes `actualizar_resultados.py`.

`python predecir.py proximos` muestra, en cambio, **todos** los partidos
pendientes cargados, no solo la próxima fecha.

Cuando un partido tiene cuotas, la tabla muestra la probabilidad del mercado
(`fuente=mercado`), porque en el backtest predice mejor que el modelo, y avisa
si los dos discrepan mucho. Sin cuotas, usa el modelo (`fuente=modelo`).

### Registro y evaluación en vivo

`--registrar` (o `--all` por defecto) guarda en la tabla `predicciones` lo que dijo el modelo de cada
partido pendiente (goles esperados y todos los mercados), lo que decía el
mercado en ese momento (cuotas y probabilidades implícitas) y la versión del
modelo (commit de git + hiperparámetros). Una predicción registrada nunca se
sobrescribe, y no se registran partidos ya jugados ni de fecha pasada.

`evaluar` cruza esas filas con los resultados reales y muestra, por versión del
modelo, RPS / LogLoss / Brier contra el mercado con intervalo de confianza, y
la calibración. `--version` filtra una sola.

`evaluar --csv hoja.csv --desde AAAA-MM-DD` exporta además las predicciones con
las columnas de la hoja de seguimiento, una fila por partido (sin la candidata,
que se pide con `--version`).

Las 68 predicciones de 2026/27 que se anotaron a mano (primer bloque de
`datos/seguimiento_predicciones.csv`) están importadas como versión
`hoja-manual-v1`. Si la base se reconstruye desde cero, se vuelven a importar
con `python scripts/importar_seguimiento.py --bloques v1` (no duplica nada). El
segundo bloque de la hoja repite predicciones que ya estaban registradas y no
se importa (D-03).

### Un partido suelto

```bash
python predecir.py partido --local Arsenal --visitante Chelsea
```

Los nombres no tienen que ser exactos: primero se busca en el catálogo de
`equipos_premier.py` (nombre oficial, corto o código: `"Manchester City"`,
`"Man City"` y `"MCI"` resuelven igual) y después por parecido (`"Arsnal"`,
`"spurs"`). Si un nombre no existe en los datos, avisa en vez de inventar uno.

| opción | para qué |
|---|---|
| `--cuotas 1.95 3.90 3.60` | compara con las probabilidades del mercado y calcula el EV; avisa si discrepan 10 o más puntos |
| `--detalle` | intervalos de incertidumbre de los parámetros (goles esperados y 1X2) |
| `--modelo-base` | usa el modelo base original (ver §5) en lugar del final |
| `--neutral` | campo neutral: reparte la ventaja de local |
| `--json` | salida en JSON para usarla desde otro programa |

### Equipos y fuerza estimada

```bash
python predecir.py equipos
python predecir.py ratings
```

`ratings` no es la tabla de posiciones: es la fuerza estimada, ya descontada la
calidad de los rivales.

### Validar el modelo

```bash
python predecir.py backtest --procesos 4
python predecir.py optimizar                 # busca el mejor xi
```

`--procesos` reparte los reajustes entre procesos (mismo resultado, unas 3
veces más rápido). Para probar un cambio hay un protocolo fijo (ver
[docs/experimentos.md](docs/experimentos.md)): se puntúan solo las temporadas
de desarrollo, se guarda el detalle por partido y se compara contra la línea
base con un intervalo de confianza.

```bash
python predecir.py backtest --protocolo dev --guardar resultados/base_dev.csv
python predecir.py backtest --protocolo dev --comparar resultados/base_dev.csv
```

El hold-out (2023/24 a 2025/26) **ya se evaluó**, una sola vez
([docs/holdout_final.md](docs/holdout_final.md)). Volver a usarlo para decidir
cambios lo contamina. Las variantes nuevas se comparan con el protocolo de
origen móvil (`scripts/origen_movil.py`, ver §6) y se confirman con la
temporada en vivo (`predecir.py evaluar`).

---

## 3. La base de datos local

`BD_SQLITE/futbol_predicciones.db` (SQLite, no versionada). Cinco tablas:

```
equipos               catálogo: nombre crudo del CSV, nombre corto, código de 3 letras, liga
partidos              fecha, temporada, liga (E0/E1), goles, equipos; los pendientes con goles NULL
estadisticas_partido  tiros, tiros a puerta, corners, faltas, tarjetas
cuotas_cierre         1x2 / más-menos 2.5 / hándicap asiático, pre-partido y de cierre
predicciones          lo que el modelo y el mercado decían antes de cada partido
```

| script (`BD_SQLITE/`) | para qué |
|---|---|
| `init_db.py` | crea el esquema (se puede repetir) |
| `cargar_datos.py` | descarga el histórico de football-data.co.uk (E0 + E1) y lo carga; se puede repetir sin duplicar. `--desde 2024` y `--ligas E1` acotan la carga |
| `actualizar_resultados.py` | sincroniza la temporada en curso de las dos ligas (la deduce de la fecha) y los próximos partidos de Premier con sus cuotas: completa resultados pendientes y mueve los aplazados, sin duplicar |
| `ingesta.py` | lo común a los dos anteriores: descarga, lectura del CSV, cuotas y escritura |
| `equipos_premier.py` | catálogo de 44 equipos para normalizar nombres |

Son lo único que se conecta a internet: `predecir.py` y `futbol/` solo leen la
base. Si football-data.co.uk todavía no publicó una temporada, avisan en vez de
fallar. De dónde sale cada columna y qué casa de apuestas hay detrás de cada
cuota: [docs/datos.md](docs/datos.md).

¿Por qué Championship? El modelo se entrena con las dos divisiones pero solo
predice y se valida en Premier. Sin el historial de Championship, un recién
ascendido llegaría sin partidos previos; con él, el modelo estima el nivel de
cada división por su cuenta.

---

## 4. Estructura del proyecto

```
predecir.py                     línea de comandos (solo lee la base local)
BD_SQLITE/                      esquema, ingesta y catálogo de equipos (ver §3)
futbol/
  fuentes/base.py               Partido + emparejamiento aproximado de nombres
  fuentes/bd_local.py           lee la base y deduce la próxima jornada
  modelo/dixon_coles.py         el modelo: ajuste, predicción, ratings, incertidumbre
  modelo/ascenso.py             detección y corrección de recién ascendidos
  modelo/mercado.py             cuotas, probabilidades implícitas, Kelly, métricas
  backtest.py                   validación walk-forward y optimización de xi
  evaluacion.py                 protocolo: calibración, ECE, intervalos bootstrap
  calibracion.py                calibración post-hoc walk-forward (diagnóstico, no adoptada)
  combinacion.py                mezcla modelo + mercado walk-forward (diagnóstico, no adoptada)
  salida.py                     top-3 de marcadores, goles totales, avisos de discrepancia
  registro.py                   tabla `predicciones`: registrar y evaluar en vivo
scripts/
  importar_seguimiento.py       importa la hoja manual a la tabla `predicciones`
  barrido.py                    barrido de hiperparámetros sobre desarrollo
  estimar_ascenso.py            reestima la corrección de ascendidos sobre desarrollo
  analizar_postproceso.py       calibración y mezcla con el mercado sobre un backtest
  evaluacion_final.py           evaluación del hold-out (ya hecha; tiene candado)
  origen_movil.py               protocolo de origen móvil para comparar variantes (D-01)
  contrafactual_2026.py         qué habría dicho cada configuración en 2026/27
datos/seguimiento_predicciones.csv   hoja manual de 2026/27 (68 + 30 predicciones)
datos/configuraciones.json      configuraciones congeladas que se registran en paralelo
tests/                          pytest, sin red ni base real
docs/
  experimentos.md               línea base y resultado de cada experimento
  holdout_final.md              informe de la evaluación final
  datos.md                      origen y limitaciones de los datos
  plan.md                       primer plan de mejoras (cerrado)
  PLAN_v2.md, PROGRESS.md       segundo plan y registro de lo ejecutado
  auditoria_v2.md               auditoría final del segundo plan y estado de los hallazgos
  DECISIONS.md                  decisiones de protocolo, esquema y CLI (D-01 a D-05)
```

Como biblioteca:

```python
from futbol.fuentes import bd_local
from futbol.modelo import DixonColes

partidos = bd_local.cargar_para_ajuste()   # Premier League + Championship
modelo = DixonColes().ajustar(partidos)

pred = modelo.predecir("Arsenal", "Chelsea", liga="E0")
print(pred.prob_local, pred.prob_empate, pred.prob_visitante)
print(pred.prob_mas_de(2.5), pred.prob_ambos_marcan)
print(pred.marcadores_probables[:3])
```

---

## 5. Cómo funciona el modelo

Se estiman a la vez, por máxima verosimilitud, **un parámetro de ataque y uno
de defensa por equipo**:

```
goles_local  ~ Poisson(exp(mu + ataque_local  - defensa_visitante + ventaja_local))
goles_visita ~ Poisson(exp(mu + ataque_visitante - defensa_local))
```

Como todos los equipos están en la misma ecuación, la fuerza del rival queda
descontada sola. Encima de eso:

1. **Ponderación temporal.** Cada partido pesa `exp(-xi · días_de_antigüedad)`.
   Por defecto `xi = 0.0018` (semivida ≈ 385 días), el que minimiza el RPS del
   backtest; se recalcula con `predecir.py optimizar`.
2. **Regularización L2 separada en fuerza y estilo.** Encoge hacia la media a
   los equipos con pocos partidos. Se penaliza por separado la *fuerza* (ataque
   + defensa, casi libre: 0.5) y el *estilo* (ataque − defensa, muy encogido:
   16), porque en el backtest la diferencia entre ataque y defensa resultó ser
   en buena parte ruido.
3. **Corrección de recién ascendidos.** En su primera temporada en Premier, un
   ascendido rinde algo peor de lo que dice su rating de Championship: ataque
   −0.043 y defensa −0.063 (escala log).
4. **Marcadores: Poisson bivariado.** Una covarianza pequeña entre los goles de
   los dos equipos reparte algo de masa entre marcadores. Reemplaza a la
   corrección τ de Dixon–Coles en la predicción (ρ se sigue estimando porque
   interviene en el ajuste).

El ajuste usa gradiente analítico con L-BFGS-B y tarda alrededor de un segundo
sobre 24.000 partidos, lo que permite reajustarlo cientos de veces en un
backtest.

Se probaron y **no** quedaron: ventaja local variable por temporada o por
equipo, nivel de goles dinámico, ρ dependiente de las λ, diagonal inflada,
binomial negativa, tiros como segunda señal, dos escalas de tiempo, descanso
entre partidos, calibración post-hoc y mezcla con
el mercado. Los números están en [docs/experimentos.md](docs/experimentos.md).

El **modelo base** original (L2 de 2.0 sobre ataque y defensa por separado,
corrección τ) se reproduce con `--modelo-base` y es la referencia contra la que
se mide todo.

Referencias: Dixon, M.J. y Coles, S.G. (1997), *Modelling Association Football
Scores and Inefficiencies in the Football Betting Market*, Applied Statistics
46(2), 265–280. Karlis, D. y Ntzoufras, I. (2003), *Analysis of sports data by
using bivariate Poisson models*, The Statistician 52(3).

---

## 6. ¿Funciona? Resultados medidos

Backtest walk-forward: cada partido se predice con un modelo ajustado solo con
partidos anteriores a su fecha, reajustado cada 7 días; se entrena con Premier
+ Championship y se puntúa solo Premier. El historial se partió de antemano en
**desarrollo** (2001/02 a 2022/23, donde se probó y afinó todo) y **hold-out**
(2023/24 a 2025/26, evaluado una sola vez con la configuración congelada).
Intervalos: bootstrap del 95%.

| | partidos | RPS modelo base | RPS modelo final | RPS mercado | final − mercado |
|---|---|---|---|---|---|
| desarrollo | 8.318 (7.980 con cuota) | 0.1974 | 0.1971 | 0.1941 | +0.0029 [+0.0020, +0.0039] |
| **hold-out** | **1.140** | **0.2027** | **0.2026** | **0.1955** | **+0.0071 [+0.0042, +0.0100]** |

*RPS = Ranked Probability Score, más bajo es mejor; el azar puro da 0.237.
"Mercado" son las probabilidades implícitas en las cuotas 1x2 pre-partido
(método potencia). Contra las cuotas de cierre reales (desde 2012/13) la
distancia del hold-out es +0.0086 [+0.0054, +0.0118].*

- **Bate al azar con holgura, pero no al mercado**, y en el hold-out queda más
  lejos que en desarrollo (+0.007 contra +0.003). La meta de quedar a menos de
  +0.002 no se alcanzó.
- **La mejora sobre el modelo base no se confirmó**: −0.0003 en desarrollo,
  −0.0002 [−0.0008, +0.0005] en el hold-out. Los hiperparámetros se eligieron
  sobre las mismas temporadas en que se medían, así que era lo esperable.
- **Calibración.** En desarrollo está bien calibrado (ECE 1X2 0.008; empate
  predicho 24,2%, real 24,7%). En el hold-out subestima los goles (56,0% de más
  de 2.5 predicho contra 58,8% real; ambos marcan 54,5% contra 58,3%) y los
  empates (22,4% contra 24,5%), tanto el modelo base como el final.
- **Mezclar el modelo con el mercado no ayuda**: el peso óptimo del modelo es
  ≈ 0.14 en desarrollo y ≈ 0.07 en el hold-out (≈ 0 contra la cuota de cierre).

### Después del hold-out: origen móvil y candidata

Los cambios posteriores se miden con otro protocolo (D-01): para cada temporada
de 2018/19 a 2025/26, la variante se elige solo con las temporadas anteriores.
Son 3.040 partidos, con reajuste cada 7 días. Incluye las temporadas del
hold-out, que ya se habían mirado, así que **no es una prueba limpia**.

| variante | RPS | diferencia con la actual | decisión |
|---|---|---|---|
| configuración actual | 0.2015 | referencia | sigue por defecto |
| dos escalas de tiempo | 0.2015 | +0.0000 [−0.0000, +0.0001] | rechazada |
| **ponderación temporal mixta** | **0.2009** | **−0.0006 [−0.0010, −0.0002]** | candidata |
| descanso entre partidos de liga | 0.2015 | +0.0000 [+0.0000, +0.0000] | rechazada |
| mixta, reajustando `xi` y fuerza | 0.2010 | −0.0005 [−0.0009, −0.0001] | no mejora a la mixta |
| mercado pre-partido | 0.1966 | | |

- **La candidata** da la mitad del peso a una memoria corta (semivida ≈ 116
  días). La diferencia es pequeña, no se confirma con reajuste cada 28 días
  (−0.0003 [−0.0006, +0.0000]) y empeora la calibración 1X2 (ECE de 0.0063 a
  0.0091). Por eso no es el modelo por defecto: se registra en paralelo.
- **Tampoco le gana al mercado**: queda a +0.0044 [+0.0027, +0.0061] de la cuota
  pre-partido.
- **La prueba limpia es 2026/27 en vivo**, con la candidata congelada desde el
  2026-12-25 y al menos 100 partidos comunes antes de decidir. Ese mínimo no
  garantiza una respuesta: para una diferencia tan pequeña harían falta unos
  1.280 partidos ([docs/auditoria_v2.md](docs/auditoria_v2.md)), así que lo más
  probable es que esta temporada no la resuelva.

### En vivo, 2026/27 (resultados hasta el 21 de diciembre de 2026)

| predicciones | partidos | RPS modelo | RPS mercado | modelo − mercado |
|---|---|---|---|---|
| hoja manual (agosto a noviembre) | 68 | 0.1996 | 0.2010 | −0.0014 [−0.0113, +0.0084] |
| registro automático (desde el 21 de noviembre) | 35 | 0.2314 | 0.2319 | −0.0006 [−0.0137, +0.0113] |

La muestra es demasiado corta para concluir nada. En los 35 partidos del
registro automático el modelo queda peor que el azar (0.2206), y el mercado
también.

Detalle: [docs/experimentos.md](docs/experimentos.md) y
[docs/holdout_final.md](docs/holdout_final.md).

---

## 7. Limitaciones

**No sirve para ganar dinero apostando.** Pierde contra el mercado de forma
sistemática y además está el margen de la casa. Una discrepancia grande entre
modelo y cuotas es mucho más probable que sea un error del modelo que una
oportunidad: en el backtest, cuando discrepan 10 puntos o más, el mercado
acierta más el 61% de las veces (62% desde 15 puntos).

**Lo que el modelo no ve:** alineaciones, lesiones, sanciones, partidos de
Champions o de copa entre semana, cambios de entrenador, partidos que no valen
nada y el clima. El mercado sí lo ve, y por eso gana. Mejorar la forma
funcional solo con resultados y tiros no cerró la brecha: lo que falta es
información.

**La brecha con el mercado no es estable:** +0.003 en las 22 temporadas de
desarrollo, +0.007 en las tres del hold-out.

**Equipos con pocos partidos:** un recién ascendido tiene el rating muy
encogido hacia la media, a propósito; el programa lo marca con `*`. Con
`--detalle` se ve cuánto se mueve la predicción por la incertidumbre de los
parámetros (aproximación de Laplace, orientativa).

**Muestras chicas:** un par de decenas de partidos no distinguen una mejora de
la suerte; `evaluar` muestra los intervalos para que se vea.

**Catálogo incompleto:** 28 clubes, casi todos de Championship, no tienen
código de tres letras en `equipos_premier.py` (ver
[docs/datos.md](docs/datos.md)). No afecta al modelo.
