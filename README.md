# PredicirUnPartido

Predice el resultado y la probabilidad de victoria de un partido de **Premier
League** con un modelo **Dixon–Coles** ajustado por máxima verosimilitud,
sobre una base de datos local en SQLite que vos mismo controlás y
actualizás.

```
python predecir.py partido --local Arsenal --visitante Chelsea
```

```
====================================================================
  Arsenal  vs  Chelsea
====================================================================

Goles esperados : 1.92 - 0.87
Marcador top    : 2-0 (11.3%)

Resultado                probabilidad   cuota justa
----------------------------------------------------
Gana Arsenal              61.5%      1.63  #####################
Empate                    22.5%      4.44  ########
Gana Chelsea               16.0%      6.26  #####
```

---

## 1. Alcance: solo Premier League

El proyecto ya no cubre 38 ligas. Predice **una sola competición, Premier
League**, sobre una base de datos local en vez de descargar CSV en cada
corrida.

- La base (`BD_SQLITE/futbol_predicciones.db`) tiene Premier League y
  Championship, de 2000/01 a la temporada en curso: 24.512 partidos jugados
  al 15-nov-2026, resultado completo.
- El modelo se entrena con **ambas** divisiones combinadas, pero solo
  predice y se valida sobre Premier League. Por qué Championship: sin su
  historial, un equipo recién ascendido llega cada temporada con cero
  partidos previos y el modelo no tiene con qué estimarlo. Con Championship
  cargado, el grafo de partidos queda conectado y el modelo separa el nivel
  de cada división solo, sin configuración manual.
- Validado contra el backtest walk-forward (ver §6): el puente a la base
  local funciona igual o mejor que el pipeline CSV que reemplazó.

---

## 2. La base de datos local

Vive en `BD_SQLITE/futbol_predicciones.db`, SQLite (cero dependencias
nuevas, es un archivo, no un servicio que mantener). Cinco tablas:

```
equipos               catálogo: nombre crudo del CSV, nombre corto oficial,
                       código de 3 letras, liga actual
partidos               fecha, temporada, liga (E0/E1), goles, equipos, fuente
estadisticas_partido   tiros, tiros a puerta, corners, faltas, tarjetas
                       (posesión: columna lista, sin dato disponible todavía)
cuotas_cierre          mercados 1x2 / over_under / hándicap asiático, pre-partido
                       y de cierre, formato largo (una fila por partido y mercado)
predicciones           lo que el modelo y el mercado decían antes de cada partido,
                       con la versión del modelo (ver 'Seguimiento en vivo')
```

De dónde sale cada columna, qué casa de apuestas hay detrás de cada cuota y
qué limitaciones tiene la fuente: [docs/datos.md](docs/datos.md).

### Scripts de mantenimiento (`BD_SQLITE/`)

| script | para qué |
|---|---|
| `init_db.py` | crea el esquema (idempotente, `CREATE TABLE IF NOT EXISTS`) |
| `cargar_datos.py` | descarga el histórico completo de football-data.co.uk (E0 + E1, de 2000/01 a la temporada en curso) y lo carga a la base. Se puede repetir: no duplica nada, y una fila con error no tira la temporada entera. `--desde 2024` y `--ligas E1` acotan la carga |
| `actualizar_resultados.py` | sincroniza la temporada en curso de las dos ligas (la deduce de la fecha, no hay que tocar el script cada año) y los próximos partidos de Premier — completa resultados pendientes y mueve de fecha los aplazados, sin duplicar nada |
| `ingesta.py` | lo que comparten los dos anteriores: descarga, lectura del CSV, cuotas y escritura en la base |
| `equipos_premier.py` | catálogo de 44 equipos (nombre oficial, nombre corto, código) usado para normalizar nombres, tanto en la ingesta como al resolver lo que escribís en `predecir.py partido` |

Los scripts de descarga manejan el caso de temporada todavía no publicada
(football-data.co.uk responde HTTP 300 con una página de error en vez de
404): lo detectan y avisan, no crashean.

```bash
python BD_SQLITE/init_db.py                # una vez, crea el esquema
python BD_SQLITE/cargar_datos.py           # carga histórico completo (tarda: 27 temporadas x 2 ligas)
python BD_SQLITE/actualizar_resultados.py  # corré esto seguido: resultados Y próximos partidos
```

`actualizar_resultados.py` hace dos cosas cada vez que corre: trae los
resultados de la jornada más reciente (completa partidos que estaban
pendientes) y trae el calendario de próximos partidos con las cuotas
actuales del mercado. Es la única parte del proyecto que todavía habla con
football-data.co.uk — todo lo demás (`predecir.py` completo) solo lee la
base local.

---

## 3. Instalación

```bash
pip install -r requirements.txt
```

`numpy` y `scipy` para el modelo; `requests` y `pandas` para los scripts de
`BD_SQLITE/`; `pytest` solo para correr los tests. Sin API keys, sin `.env`,
sin cuentas.

---

## 4. Uso del predictor

### Predecir un partido

```bash
python predecir.py partido --local Arsenal --visitante Chelsea
```

Los nombres no tienen que ser exactos. Dos caminos, en este orden:
1. El catálogo de `equipos_premier.py` — reconoce nombre oficial, nombre
   corto y el código de 3 letras (`"Manchester City"`, `"Man City"`, `"MCI"`
   resuelven igual).
2. Si no matchea ahí, cae al emparejamiento aproximado de `base.py` —
   típos como `"Arsnal"` o abreviaciones como `"spurs"` también resuelven.

Si un nombre no existe en los datos, no se inventa uno parecido: avisa.

Opciones útiles:

| opción | para qué |
|---|---|
| `--cuotas 1.95 3.90 3.60` | compara tus probabilidades con las del mercado y calcula el EV; avisa si discrepan 10 o más puntos |
| `--detalle` | agrega los intervalos de incertidumbre de los parámetros (goles esperados y 1X2) |
| `--modelo-base` | usa el modelo base original (ver §5) en lugar del final |
| `--neutral` | campo neutral: reparte la ventaja de local |
| `--json` | salida en JSON para usarla desde otro programa |

### Ver los equipos y la fuerza estimada

```bash
python predecir.py equipos
python predecir.py ratings
```

`ratings` no es la tabla de posiciones: es la fuerza real estimada, ya
descontada la calidad de los rivales a los que se enfrentó cada equipo.

### Validar el modelo

```bash
python predecir.py backtest
python predecir.py optimizar     # busca el mejor xi
```

`backtest --procesos 4` reparte los reajustes entre procesos (mismo resultado,
unas 3 veces más rápido). Para probar un cambio al modelo hay un protocolo fijo (ver
[docs/experimentos.md](docs/experimentos.md)): se puntúan solo las temporadas
de desarrollo, se guarda el detalle por partido y se compara contra la línea
base con un intervalo de confianza.

```bash
python predecir.py backtest --protocolo dev --guardar resultados/base_dev.csv
python predecir.py backtest --protocolo dev --comparar resultados/base_dev.csv
```

Las temporadas 2023/24 a 2025/26 quedan reservadas como hold-out para la
evaluación final; `--protocolo holdout` pide una confirmación explícita.

### Tests

```bash
python -m pytest
```

Corren en segundos, sin red y sin tocar la base real. Cubren el gradiente
analítico contra diferencias finitas, la coherencia de las probabilidades, la
conversión de cuotas y las métricas, la detección de ascendidos, la ingesta y
—lo más importante— que el backtest nunca use datos de la fecha del partido o
posteriores.

### Seguimiento en vivo (registro automático)

```bash
python predecir.py proximos --registrar   # antes de cada jornada
python BD_SQLITE/actualizar_resultados.py # después: trae los resultados
python predecir.py evaluar                # métricas en vivo, por versión del modelo
```

`--registrar` guarda en la tabla `predicciones` lo que el modelo dijo de cada
partido pendiente (goles esperados y todos los mercados), lo que decía el
mercado en ese momento (cuotas y probabilidades implícitas) y la versión del
modelo (commit de git + hiperparámetros). Reglas: una predicción registrada
nunca se sobrescribe, y no se registran partidos ya jugados ni de fecha
pasada. `evaluar` cruza esas filas con los resultados reales y muestra, por
versión del modelo, RPS / LogLoss / Brier contra el mercado con intervalo de
confianza, y la calibración.

Las 68 predicciones de 2026/27 que se llevaban a mano están importadas como
versión `hoja-manual` (`python scripts/importar_seguimiento.py`, repetible).
Sin las cuotas del momento, `evaluar` las compara con las 1x2 pre-partido de
la base y lo avisa. `scripts/evaluar_seguimiento.py` sigue recalculando las
métricas de la hoja CSV, sin usar la base.

### Próximos partidos

```bash
python predecir.py proximos
python predecir.py --all        # solo la próxima fecha (jornada) completa
```

`--all` es un atajo de `proximos --jornada` y acepta las mismas opciones
(`--registrar`, `--detalle`). La base no guarda el número de jornada: se deduce
desde el primer partido de hoy en adelante, sumando partidos mientras ningún
equipo repita y no pasen más de 4 días. Si no hay ninguno cargado, responde
"No hay siguiente fecha cargada".

Lee de la base local igual que todo lo demás — cero descargas en vivo desde
`predecir.py`. Los partidos que todavía no se jugaron quedan en `partidos`
con `goles_local`/`goles_visitante` en `NULL`; cuando se juegan,
`actualizar_resultados.py` completa esa misma fila con el resultado real
(mismo `UPSERT`, no se duplica nada). Si no corriste
`actualizar_resultados.py` últimamente, este comando avisa y no muestra
nada — no se inventa partidos.

---

## 5. Cómo funciona el modelo

Se estiman a la vez, por máxima verosimilitud, **un parámetro de ataque y
uno de defensa para cada equipo**:

```
goles_local  ~ Poisson(exp(mu + ataque_local  - defensa_visitante + ventaja_local))
goles_visita ~ Poisson(exp(mu + ataque_visitante - defensa_local))
```

Como todos los equipos aparecen en la misma ecuación, la fuerza del rival
queda descontada automáticamente. Encima de eso:

1. **Ponderación temporal.** Cada partido pesa
   `exp(-xi · días_de_antigüedad)`. El valor por defecto (`xi = 0.0018`,
   semivida ≈ 385 días) salió de minimizar el RPS del backtest.
   Recalculable con `predecir.py optimizar`.

2. **Regularización L2 separada en fuerza y estilo.** Encoge hacia la media
   a los equipos con pocos partidos — un recién ascendido no se lleva un
   rating extremo por una racha corta. Se penaliza por separado la *fuerza*
   del equipo (ataque + defensa, casi libre: 0.5) y su *estilo* (ataque −
   defensa, muy encogido: 16), porque en el backtest la diferencia entre el
   ataque y la defensa de un equipo resultó ser en buena parte ruido.

3. **Corrección de recién ascendidos.** Un equipo en su primera temporada
   de vuelta en la Premier rinde algo peor de lo que dice su rating de
   Championship; se le aplica un ajuste fijo (ataque −0.043, defensa −0.063
   en escala log).

4. **Marcadores: Poisson bivariado.** Los goles de los dos equipos tienen una
   covarianza pequeña (estimada después del ajuste), que reparte algo de
   masa entre marcadores. Reemplaza a la corrección τ de Dixon–Coles en la
   predicción (el ρ de τ sigue estimándose porque interviene en el ajuste).

Qué se probó y **no** quedó: ventaja local variable por temporada o por
equipo, nivel de goles dinámico, ρ dependiente de las λ, diagonal inflada,
binomial negativa, tiros como segunda señal, calibración post-hoc y mezcla
con el mercado. Todo con sus números en [docs/experimentos.md](docs/experimentos.md).

El **modelo base** original (L2 clásico de 2.0 sobre ataque y defensa por
separado, corrección τ) se reproduce con `--modelo-base` y es la referencia
contra la que se mide todo lo demás.

El ajuste usa gradiente analítico con L-BFGS-B: se ajusta en un segundo
aproximadamente sobre 24.000 partidos, lo que hace viable reajustar el modelo
cientos de veces durante un backtest.

Referencias: Dixon, M.J. y Coles, S.G. (1997), *Modelling Association
Football Scores and Inefficiencies in the Football Betting Market*, Applied
Statistics 46(2), 265–280. Karlis, D. y Ntzoufras, I. (2003), *Analysis of
sports data by using bivariate Poisson models*, The Statistician 52(3).

---

## 6. ¿Funciona? Resultados medidos

Backtest walk-forward (cada partido se predice con un modelo ajustado solo
con partidos anteriores a su fecha, reajustado cada 7 días). Se entrena con
Premier League + Championship y se puntúa solo Premier League. El historial
se partió de antemano: **desarrollo** (2001/02 a 2022/23, donde se probó y se
afinó todo) y **hold-out** (2023/24 a 2025/26, evaluado una sola vez al final,
con la configuración ya congelada). Intervalos: bootstrap del 95%.

| | partidos | RPS modelo base | RPS modelo final | RPS mercado | final − mercado |
|---|---|---|---|---|---|
| desarrollo | 8.318 (7.980 con cuota) | 0.1974 | 0.1971 | 0.1941 | +0.0029 [+0.0020, +0.0039] |
| **hold-out** | **1.140** | **0.2027** | **0.2026** | **0.1955** | **+0.0071 [+0.0042, +0.0100]** |

*RPS = Ranked Probability Score, más bajo es mejor; el azar puro da 0.237.
"Mercado" son las probabilidades implícitas en las cuotas 1x2 pre-partido
(método potencia). Contra las cuotas de cierre reales (disponibles desde
2012/13) la distancia del hold-out es +0.0086 [+0.0054, +0.0118].*

Lo que dicen estos números:

- **El modelo bate al azar con holgura, pero no al mercado, y no se le acerca
  tanto como en desarrollo.** En desarrollo está a +0.003 de RPS; en el
  hold-out, a +0.007, con intervalos que no incluyen el cero. La meta de
  quedar a menos de +0.002 no se alcanzó.
- **La mejora sobre el modelo base no se confirmó.** En desarrollo, las
  correcciones aceptadas (regularización separada y Poisson bivariado) daban
  −0.0003 de RPS [−0.0005, −0.0000]. En el hold-out, −0.0002 [−0.0008, +0.0005]:
  sin diferencia demostrable. Los hiperparámetros se habían elegido sobre las
  mismas temporadas en que se medían, así que era lo esperable.
- **Calibración.** En desarrollo está bien calibrado (ECE 1X2 0.008; empate
  predicho ≈ 24,5%, real 24,7%). En el hold-out hay dos desvíos que se repiten
  en el modelo base y en el final: subestima los goles (predice 56,0% de más de
  2.5 y pasa el 58,8%; 54,5% de ambos marcan contra 58,3%) y subestima los
  empates (22,4% predicho contra 24,5% real). Es un cambio de las propias
  temporadas más que un defecto estructural: en desarrollo no aparecía.
- **Mezclar el modelo con el mercado no ayuda.** El peso óptimo del modelo
  es ≈ 0.14 en desarrollo y ≈ 0.07 en el hold-out (≈ 0 contra la cuota de
  cierre); la mezcla no le gana al mercado.
- **La evidencia en vivo (68 partidos de 2026/27) es demasiado corta para
  concluir nada:** el RPS del modelo fue 0.1996 y el del mercado 0.2010, con un
  intervalo de la diferencia de −0.011 a +0.008.

Todos los experimentos (aceptados y rechazados), con su tabla de
resultados, están en [docs/experimentos.md](docs/experimentos.md); el informe
completo del hold-out, en [docs/holdout_final.md](docs/holdout_final.md).

---

## 7. Limitaciones (léelas)

**No sirve para ganar dinero apostando.** El modelo pierde contra el
mercado de forma sistemática (ver §6), y encima hay que pagar el margen de
la casa. Cualquier discrepancia grande entre el modelo y las cuotas es
mucho más probable que sea un error del modelo que una oportunidad real: en
el backtest, cuando discrepan 10 o más puntos, el mercado acierta más el 61%
de las veces (62% desde 15 puntos). Por eso `proximos` muestra directamente la
probabilidad del mercado cuando hay cuotas, y avisa de la discrepancia.

**Lo que el modelo no ve:** alineaciones, lesiones, sanciones, si el equipo
tiene partido de Champions o de copa entre semana, cambios de entrenador,
si el partido no vale nada porque ya está todo decidido, y el clima. Todo
eso sí lo ve el mercado, y por eso gana. Los intentos de mejorar el modelo
solo con resultados y tiros no cerraron la brecha (ver
[docs/experimentos.md](docs/experimentos.md)): lo que falta es información, no
una forma funcional mejor.

**La brecha con el mercado no es estable.** Se midió +0.003 en 22 temporadas y
+0.007 en las tres últimas. No hay motivo para esperar que se achique sola.

**Equipos con pocos partidos.** Un recién ascendido tiene el rating muy
encogido hacia la media (la regularización lo hace a propósito); el
programa lo marca y avisa. Con `--detalle` se ve cuánto se mueve la
predicción por la incertidumbre de los parámetros (intervalos orientativos,
aproximación de Laplace sobre el Hessiano).

**Muestras chicas.** Un par de decenas de partidos no permiten distinguir una
mejora de la suerte; `predecir.py evaluar` muestra los intervalos para que se
vea.

---

## 8. Estructura del proyecto

```
predecir.py                     interfaz de línea de comandos -- solo lee la base local
BD_SQLITE/
  init_db.py                    crea el esquema
  ingesta.py                    descarga, lectura de CSV y escritura (común a los dos de abajo)
  cargar_datos.py               ingesta histórica completa (E0 + E1)
  actualizar_resultados.py      sincroniza resultados Y próximos partidos
  equipos_premier.py            catálogo de equipos: nombre oficial/corto/código
  futbol_predicciones.db        la base en sí (no versionada, ver .gitignore)
futbol/
  fuentes/
    base.py                     Partido + emparejamiento aproximado de nombres
    bd_local.py                  lee BD_SQLITE/ y arma la lista de Partido para el modelo
  modelo/
    dixon_coles.py               el modelo: ajuste, predicción y ratings
    ascenso.py                   detección de recién ascendidos
    mercado.py                   cuotas, probabilidades implícitas, Kelly, métricas
  backtest.py                   validación walk-forward y optimización de xi
  evaluacion.py                 protocolo: calibración, ECE, intervalos bootstrap
  calibracion.py                temperatura / Platt / isotónica, walk-forward (no se adoptó)
  combinacion.py                mezcla modelo + mercado, walk-forward (no se adoptó)
  salida.py                     top-3 de marcadores, goles totales, avisos de discrepancia
  registro.py                   tabla `predicciones`: registrar y evaluar en vivo
scripts/
  evaluar_seguimiento.py        métricas de la hoja de seguimiento manual
  importar_seguimiento.py       importa esa hoja a la tabla `predicciones`
  barrido.py                    barrido de hiperparámetros solo sobre desarrollo
  analizar_postproceso.py       calibración y mezcla con el mercado sobre un backtest
  estimar_ascenso.py            reestima la corrección de ascendidos con desarrollo
  evaluacion_final.py           evaluación del hold-out, una sola vez (con candado)
datos/
  seguimiento_predicciones.csv  68 predicciones en vivo de 2026/27
tests/                          pytest, sin red ni base real
docs/
  plan.md                       plan de mejoras por fases y decisiones tomadas
  experimentos.md               línea base y resultado de cada experimento
  datos.md                      de dónde sale cada dato
  holdout_final.md              informe de la evaluación final del hold-out
```

No queda ningún módulo que descargue CSV en vivo dentro de `predecir.py`/
`futbol/` -- eso es trabajo exclusivo de los scripts de `BD_SQLITE/`, que se
corren aparte y por separado del predictor.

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
