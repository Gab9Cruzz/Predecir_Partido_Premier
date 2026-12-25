# Registro de experimentos

Cada cambio al modelo se prueba contra la línea base con el mismo protocolo y
deja una fila en esta tabla, se acepte o no.

## Protocolo

Este es el protocolo de las filas 0 a 16. El hold-out ya se evaluó, el
15-nov-2026. Las filas 18 a 23 usan el de origen móvil (D-01), descrito en
"Fase C"; la 17 es un diagnóstico en vivo.

- **Desarrollo**: se puntúan las temporadas hasta 2022/23. Todo lo que se prueba
  y se ajusta, se prueba y se ajusta acá.
- **Hold-out**: 2023/24, 2024/25 y 2025/26. Se evalúa una sola vez, al final
  (Fase 5), con la configuración ya elegida. Hasta entonces no se mira.
- Backtest walk-forward: cada partido se predice con un modelo ajustado solo con
  partidos anteriores a su fecha (reajuste cada 7 días). Se entrena con Premier
  + Championship y se puntúa solo Premier.
- **Criterio de aceptación**: diferencia de RPS contra la línea base con
  intervalo de confianza bootstrap del 95% (pareado por partido, 10.000
  remuestreos). Si el intervalo cruza el cero, no es una mejora: se documenta y
  se revierte.
- "Mercado" son las cuotas 1x2 pre-partido; "cierre" son las de cierre real
  (solo desde 2012/13). Ver `docs/datos.md`.

Cómo se reproduce una fila (las marcadas con \* salen del barrido con reajuste cada 28 días,
que tiene su propia línea base, 0.19776, y un intervalo aproximado de ±1.96 errores
estándar; las aceptadas se confirman siempre con el reajuste de 7 días y el bootstrap):

```bash
python predecir.py backtest --protocolo dev --guardar resultados/base_dev.csv   # línea base
python predecir.py backtest --protocolo dev --comparar resultados/base_dev.csv  # un cambio contra ella
```

## Tabla de resultados (desarrollo)

Δ RPS es *experimento − línea base*: negativo es mejor. ECE es el de las tres
probabilidades 1X2 juntas.

| # | experimento | partidos | RPS | Δ RPS vs base (IC 95%) | LogLoss | ECE 1X2 | decisión | por qué |
|---|---|---|---|---|---|---|---|---|
| 0 | Código original, datos originales | 8.228 | 0.1973 | — | 0.9725 | 0.0113 | sustituida | A la base le faltaban 282 partidos (90 de Premier) que la ingesta descartaba en silencio |
| 1 | **Línea base**: mismo modelo, datos corregidos | 8.318 | 0.1974 | referencia | 0.9734 | 0.0112 | referencia | Mismo código de modelo; solo cambian los datos. Los 90 partidos de más son de 2003/04 y 2004/05 |
| 2 | Regularización separada: fuerza (ataque + defensa) con 0.5 y estilo (ataque − defensa) con 16 | 8.318 | 0.1972 | −0.00023 [−0.00045, −0.00001] | 0.9724 | 0.0078 | **aceptado**, aún no es el valor por defecto | Mejora real pero mínima: el límite superior del intervalo roza el cero. Los valores se eligieron en este mismo desarrollo (ver abajo). El ECE de 1X2 baja de 0.0112 a 0.0078 y el de +2.5 goles de 0.029 a 0.015 |
| 3 | Ventaja local distinta en cada temporada (camino aleatorio, rigidez 300) | 8.318 | 0.19775 \* | −0.00001 [−0.00009, +0.00007] \* | 0.9744 | — | **rechazado** | Sin mejora. Con poca rigidez (30) empeora: +0.00011 |
| 4 | Ventaja local propia de cada equipo (ridge 100) | 8.318 | 0.19775 \* | −0.00001 [−0.00007, +0.00005] \* | 0.9743 | — | **rechazado** | Sin mejora. Con poco ridge (10) empeora: +0.00015 |
| 5 | Nivel de goles (mu) distinto en cada temporada (rigidez 1000) | 8.318 | 0.19777 \* | +0.00001 [−0.00001, +0.00003] \* | 0.9745 | — | **rechazado** | Peor en todas las rigideces; solo se acerca a la base cuando la rigidez lo hace igual a ella |
| 6 | ρ de Dixon–Coles dependiente de los goles esperados | 8.318 | 0.19776 \* | −0.00000 [−0.00006, +0.00006] \* | 0.9744 | — | **rechazado** | Sin efecto |
| 7 | Diagonal inflada (Karlis y Ntzoufras) | 8.318 | 0.19783 \* | +0.00007 [+0.00001, +0.00013] \* | 0.9746 | — | **rechazado** | Empeora |
| 8 | **Poisson bivariado con covarianza** (sin hiperparámetros: se estima sola) | 8.318 | 0.19733 | −0.00010 [−0.00016, −0.00004] | 0.9731 | 0.0099 | **aceptado**, aún no es el valor por defecto | Mejora mínima pero el intervalo no cruza el cero. LogLoss y Brier no se separan de la base (los intervalos cruzan el cero) |
| 9 | Binomial negativa en lugar de Poisson (sobredispersión) | 8.318 | 0.19776 \* | +0.00000 [+0.00000, +0.00000] \* | 0.9744 | — | **rechazado** | La sobredispersión estimada es la mínima permitida (α = 0.0001): los goles son Poisson dados los λ |
| 10 | Ratings con tiros: xG proxy mezclado con los goles (peso 0.9 en goles) | 8.318 | 0.19768 \* | −0.00008 [−0.00018, +0.00002] \* | 0.9742 | — | **rechazado** | No se separa del ruido; con más peso al proxy empeora (+0.0015 con 0.25) |
| 11 | Reajuste de `xi` y de la regularización sobre la estructura aceptada (2 + 8) | 8.318 | 0.19714 (xi 0.0018) | `xi` 0.0025 contra la configuración 13: −0.00013 [−0.00036, +0.00010] | 0.9710 | 0.0103 | **sin cambios** | Ningún valor se separa del ruido; los actuales (xi 0.0018, 0.5 / 16) se mantienen |
| 12 | Revalidación de `CORRECCION_ASCENSO` con solo desarrollo | 8.318 | 0.19746 \* | sin corrección: +0.00016 (ee 0.00014); estimada: +0.00005 (ee 0.00004) \* | 0.9732 | — | **sin cambios** | La constante actual es compatible con la reestimada y mejor que no corregir; se conserva |
| 13 | **Configuración final** = 2 + 8 (fuerza 0.5, estilo 16, Poisson bivariado, xi 0.0018) | 8.318 | 0.19714 | −0.00029 [−0.00055, −0.00004] | 0.9722 | 0.0078 | **adoptada** | Es el modelo por defecto desde este punto; las filas 2 y 8 se suman casi exactamente |
| 14 | Calibración 1X2 por temperatura, walk-forward (sobre la config. final) | 7.220 | — | +0.00002 [−0.00011, +0.00015] | — | 0.0081 → 0.0083 | **rechazado** | El modelo final ya está calibrado; con el base daba −0.00027 [−0.00058, +0.00004] |
| 15 | Calibración de +2.5 goles y de ambos marcan (Platt / isotónica) | 7.220 | — | Brier +2.5: −0.00001 [−0.00056, +0.00052] (Platt) | — | ECE +2.5: 0.0171 → 0.0093 | **rechazado** | Baja el ECE pero no el Brier; la isotónica empeora ambos marcan (+0.00063) |
| 16 | Mezclar modelo y mercado (regresión logística, walk-forward) | 6.840 | 0.1934 (mezcla) / 0.1932 (mercado) | mezcla − mercado: +0.00019 [−0.00009, +0.00047] | — | — | **rechazado** | Peso del modelo ≈ 0.14 (0.06 contra el cierre); la mezcla no le gana al mercado |
| 17 | Seguimiento en vivo 2026/27: ¿por qué subió el RPS? (veredicto sobre H1, sin cambiar el modelo) | 27 (bloque nuevo) | 0.2407 registrado / 0.2437 mercado | final − base: +0.0060 [+0.0000, +0.0124] (27); +0.0064 [−0.0002, +0.0140] (20, solo base) | — | — | **diagnóstico** | Sobre todo muestra: el mercado subió lo mismo que el modelo (+0.043 contra +0.041). Efecto del modelo pequeño y al límite (~+0.006); transcripción: 0 |
| 18 | **Línea base de origen móvil** (D-01): configuración actual, Premier 2018/19–2025/26 | 3.040 | 0.2015 (reajuste 7) / 0.2021 (reajuste 28) | referencia de la Fase C; contra el mercado pre-partido +0.0049 [+0.0031, +0.0068], contra el cierre +0.0061 [+0.0041, +0.0082] | — | 0.0063 | referencia | Cada experimento de la Fase C se compara con esta fila; sesgo de selección a su favor en S ≤ 2022/23 (R8) |
| 19 | Dos escalas de tiempo: nivel de liga y ventaja local con `xi_nivel` ∈ {0.004, 0.008, 0.016} × ridge ∈ {1, 10, 100} (origen móvil) | 3.040 | 0.2015 (reajuste 7) / 0.2021 (reajuste 28) | procedimiento − actual: +0.0000 [−0.0000, +0.0001] (7); +0.0000 [+0.0000, +0.0000] (28) | — | 0.0064 | **rechazado** | El procedimiento elige `actual` en 7 de 8 temporadas (en las 8 con reajuste 28). Adaptar el nivel más rápido empeora el pasado, como en 3 y 5. Código en `rechazado/exp19-dos-escalas` |
| 20 | **Ponderación temporal mixta**: `peso_corto` ∈ {0.1, 0.25, 0.5} × `xi_corto` ∈ {0.006, 0.012, 0.025} (origen móvil) | 3.040 | 0.2009 (reajuste 7) / 0.2018 (reajuste 28) | procedimiento − actual: −0.0006 [−0.0010, −0.0002] (7); −0.0003 [−0.0006, +0.0000] (28) | — | 0.0091 | **aceptado** | Mejora en los dos subtotales (2018/19–2022/23 −0.0005, 2023/24–2025/26 −0.0007). Para 2026/27 elegiría `peso_corto` 0.5 y `xi_corto` 0.006, en el borde de la rejilla. Sube el ECE 1X2 (0.0063 → 0.0091) |
| 21 | Empate reciente (diagonal inflada con θ ponderado en el tiempo) | — | — | — | — | — | **no ejecutado por condición** | Sesgo de empates de la línea base positivo en 3 de 7 temporadas (pedía ≥ 6) y agrupado +0.0077 [−0.0086, +0.0235] (pedía IC > 0) |
| 22 | Descanso entre partidos de liga: β·(z_local − z_visitante), ridge ∈ {1, 10, 100} (origen móvil) | 3.040 | 0.2015 (reajuste 7) / 0.2021 (reajuste 28) | procedimiento − actual: +0.0000 [+0.0000, +0.0000] (7 y 28) | — | 0.0063 | **rechazado** | El procedimiento elige `actual` en las 8 temporadas. β estimado con todos los datos ≈ −0.09 (signo contrario al esperado). Código en `rechazado/exp22-descanso` |
| 23 | Reajuste de `xi` ∈ {0.0014, 0.0018, 0.0025} × fuerza ∈ {0.25, 0.5, 1} sobre la ponderación mixta de la fila 20 (origen móvil) | 3.040 | 0.2010 (reajuste 7) / 0.2019 (reajuste 28) | procedimiento − actual: −0.0005 [−0.0009, −0.0001] (7); −0.0002 [−0.0005, +0.0001] (28). Contra el procedimiento de la fila 20: +0.00005 [−0.00011, +0.00020] (7) | — | 0.0099 | **sin cambios** | No mejora a la fila 20 y para 2026/27 elige sus mismos hiperparámetros (`xi` 0.0018, fuerza 0.5) |

## Línea base en detalle (fila 1)

xi = 0.0018, regularización = 2.0, corrección de ascenso (−0.043, −0.063).
8.318 partidos de Premier, del 16-sep-2001 al 28-may-2023.

### 1X2 contra el mercado

| comparación | partidos | RPS modelo | RPS mercado | modelo − mercado (IC 95%) | LogLoss modelo / mercado | Brier modelo / mercado |
|---|---|---|---|---|---|---|
| cuotas pre-partido | 7.980 | 0.1972 | 0.1941 | +0.0032 [+0.0022, +0.0042] | 0.9724 / 0.9620 | 0.5782 / 0.5712 |
| cuotas de cierre | 4.180 | 0.1981 | 0.1935 | +0.0046 [+0.0030, +0.0062] | 0.9682 / 0.9540 | 0.5741 / 0.5641 |

Azar (1/3 a cada resultado): RPS 0.2365, LogLoss 1.0986, Brier 0.6667.
Acierto: modelo 53,5%, mercado pre-partido 54,2%.

### Calibración

| mercado | ECE modelo | ECE mercado | predicho | real |
|---|---|---|---|---|
| 1X2 (tres probabilidades juntas) | 0.0112 | 0.0085 | L/E/V 44,8 / 24,9 / 30,3% | 45,9 / 24,7 / 29,3% |
| +2.5 goles | 0.0294 | 0.0054 | 49,6% | 50,6% |
| ambos marcan | 0.0111 | — | 50,1% | 50,3% |

1X2 por tramos:

| tramo | n | predicho | observado | diferencia |
|---|---|---|---|---|
| 0–10% | 669 | 7,5% | 5,8% | −1,7 |
| 10–20% | 3.255 | 15,9% | 13,8% | −2,1 |
| 20–30% | 10.159 | 25,6% | 25,2% | −0,4 |
| 30–40% | 3.875 | 34,4% | 34,4% | 0,0 |
| 40–50% | 3.003 | 44,8% | 44,1% | −0,7 |
| 50–60% | 2.008 | 54,5% | 58,4% | +4,0 |
| 60–70% | 1.141 | 64,7% | 67,5% | +2,8 |
| 70–80% | 693 | 74,2% | 77,8% | +3,6 |
| 80–90% | 148 | 83,2% | 85,1% | +1,9 |

+2.5 goles por tramos (Brier modelo 0.2477, mercado 0.2451; diferencia +0.0027,
IC 95% [+0.0015, +0.0038]):

| tramo | n | predicho | observado | diferencia |
|---|---|---|---|---|
| 30–40% | 1.007 | 36,8% | 41,1% | +4,3 |
| 40–50% | 3.427 | 45,4% | 48,8% | +3,4 |
| 50–60% | 2.894 | 54,4% | 53,4% | −1,1 |
| 60–70% | 866 | 63,5% | 58,5% | −5,0 |

Ambos marcan: bien calibrado salvo el tramo 60–70% (377 partidos: predicho
62,0%, observado 52,3%).

Goles por partido: esperados 2,672, reales 2,689 (local 1,510 contra 1,525;
visitante 1,162 contra 1,163).

## Hipótesis de partida, contrastadas en desarrollo

Salieron de 68 partidos en vivo de 2026/27; el backtest dice esto:

| hipótesis | veredicto | evidencia en desarrollo |
|---|---|---|
| 1. El empate está infravalorado | no se sostiene | Empate predicho 24,9%, real 24,7%. En partidos parejos (1.664), 28,0% contra 28,4%. El mercado tampoco pone nunca el empate como resultado más probable |
| 2. Goles y ventaja local sobreestimados | no se sostiene en agregado | Esperados 2,672, reales 2,689. El sesgo por temporada va de −0,16 a +0,11, así que el +0,13 de 2026/27 está apenas fuera de ese rango y no prueba un sesgo. La ventaja local no está inflada, pero sigue los cambios con retraso (2020/21: estimada 0,18, real 0,01) |
| 3. Mala calibración en los extremos | confirmada | Los favoritos (50–80%, 3.842 casos) ganan el 64,6% cuando se predice 61,0%, y los resultados de 0–20% (3.924 casos) ocurren el 12,4% cuando se predice 14,5%. El mercado no tiene ese sesgo |

Hallazgo que no estaba en la lista: las probabilidades de goles totales están
sobreconfiadas (ver la tabla de +2.5). Leído junto con la hipótesis 3: el
modelo encoge demasiado la diferencia de fuerza entre equipos y demasiado poco
su estilo goleador.

## Experimento 2 — regularización separada de fuerza y estilo

**Idea.** La penalización L2 sobre ataque y defensa por separado equivale a
penalizar con el mismo peso dos combinaciones: la *fuerza* del equipo
(ataque + defensa) y su *estilo* (ataque − defensa, cuánto de su juego va al
ataque frente a la defensa). El backtest sugería que el modelo encoge demasiado
la fuerza y demasiado poco el estilo, así que se les da pesos distintos:
`DixonColes(regularizacion=..., regularizacion_estilo=...)`. Con los dos
iguales es exactamente el modelo base.

**Cómo se eligieron los valores.** Barrido sobre desarrollo con reajuste cada
28 días (`scripts/barrido.py`), 20 combinaciones. Diferencia de RPS contra el
modelo base (error estándar entre paréntesis, 0.0001 en las celdas de abajo):

| fuerza \ estilo | 2 | 4 | 8 | 16 | 64 |
|---|---|---|---|---|---|
| 0.1 | | | | −0.00022 | −0.00024 |
| 0.25 | | | | −0.00023 | −0.00025 |
| 0.5 | −0.00018 | −0.00019 | −0.00021 | **−0.00023** | −0.00026 |
| 1 | −0.00015 | −0.00016 | −0.00018 | −0.00021 | |
| 2 (base) | 0 | −0.00001 | −0.00003 | −0.00006 | |
| 4 | +0.00049 | +0.00047 | +0.00045 | +0.00043 | |

Lecturas: penalizar la fuerza más de lo que está (4) empeora claramente; menos
(0.5 o menos) mejora; y de ahí para abajo la mejora se aplana en torno a
−0.00025. En la mejor zona el estilo se penaliza tanto que prácticamente
desaparece: **la diferencia entre ataque y defensa de cada equipo es, en
buena parte, ruido**. Se tomó el punto medio de la meseta (0.5, 16) y no el
mínimo del barrido (0.5, 64) para no quedarse con el extremo.

**Resultado** (reajuste cada 7 días, contra la línea base, 8.318 partidos):

| métrica | base | experimento 2 | diferencia (IC 95%) |
|---|---|---|---|
| RPS | 0.19743 | 0.19720 | −0.00023 [−0.00045, −0.00001] |
| LogLoss | 0.9734 | 0.9724 | −0.00093 [−0.00170, −0.00017] |
| Brier 1X2 | 0.5789 | 0.5783 | −0.00060 [−0.00109, −0.00011] |
| Brier +2.5 goles | 0.2477 | 0.2470 | −0.00076 [−0.00120, −0.00032] |
| Brier ambos marcan | 0.2488 | 0.2484 | −0.00038 [−0.00074, −0.00002] |
| ECE 1X2 | 0.0112 | 0.0078 | |
| ECE +2.5 goles | 0.0294 | 0.0149 | |
| ECE ambos marcan | 0.0111 | 0.0093 | |
| modelo − mercado, RPS | +0.0032 [+0.0022, +0.0042] | +0.0030 [+0.0020, +0.0040] | |
| modelo − cierre, RPS | +0.0046 [+0.0030, +0.0062] | +0.0044 [+0.0028, +0.0060] | |

**Decisión: aceptado, con reservas.** Cumple la regla (el intervalo no cruza el
cero), pero la mejora es de dos milésimas de RPS y el límite superior está a
−0.00001. Además, los valores se eligieron mirando estas mismas temporadas, así
que la cifra está algo inflada; la confirmación honesta es el hold-out.
Lo más claro es la mejora de la calibración de goles totales (+2.5).
Todavía no es el valor por defecto: los experimentos siguientes se comparan
contra la misma línea base y la configuración final se fija al terminar.

## Experimentos 3 y 4 — ventaja local variable (rechazados)

**Idea.** Desde 2020 la ventaja de local de la Premier bajó, y una ventaja
constante durante 26 temporadas podía estar inflada. En el backtest la ventaja
estimada iba con retraso (2020/21: estimada 0.18, real 0.01). Se probaron dos
formas de flexibilizarla: (3) una ventaja por temporada, unidas por un camino
aleatorio con rigidez `ventaja_temporada`; (4) una ventaja propia de cada
equipo sumada a la general, con ridge `ventaja_equipo`.

**Resultado** (barrido sobre desarrollo, reajuste cada 28 días, diferencia de
RPS contra la base con su error estándar):

| rigidez / ridge | 10 | 30 | 100 | 300 | 1000 |
|---|---|---|---|---|---|
| por temporada | | +0.00011 (0.00010) | +0.00002 (0.00007) | −0.00001 (0.00004) | −0.00001 (0.00002) |
| por equipo | +0.00015 (0.00014) | +0.00001 (0.00007) | −0.00001 (0.00003) | −0.00001 (0.00001) | |

**Decisión: ambos rechazados.** Cuanto más libre es la ventaja, peor; cuanto
más rígida, más se parece a la base y la diferencia se vuelve cero. Nunca hay
una mejora. Probable explicación: la ventaja global ya se adapta porque la
verosimilitud pondera por antigüedad (semivida de 385 días), así que ya sigue
los cambios; el desfase de 2020/21 fue un caso único (partidos sin público) y
lo que se gana siguiéndolo se pierde en el ruido de las otras 22 temporadas.
La hipótesis 2 de partida (ventaja local inflada) queda **descartada** en
desarrollo: el modelo no sobreestima la ventaja en promedio (predice 44,8% de
victorias locales, real 45,9%). El código quedó archivado en la rama local
`rechazado/exp3-ventaja-local-variable` (no está en `mejoras-fable`).

## Experimento 5 — nivel de goles dinámico (rechazado)

**Idea.** El nivel de goles `mu` es fijo por liga; el sesgo medio de goles por
temporada va de −0.16 a +0.11. Se probó un `mu` distinto por liga y temporada,
unido por un camino aleatorio (`nivel_temporada`, rigidez).

| rigidez | 10 | 30 | 100 | 300 | 1000 |
|---|---|---|---|---|---|
| ΔRPS contra la base (ee) | +0.00012 (0.00004) | +0.00009 (0.00003) | +0.00005 (0.00002) | +0.00002 (0.00001) | +0.00001 (0.00001) |

**Decisión: rechazado.** Empeora en todos los valores, y de forma
estadísticamente clara con poca rigidez. El `mu` fijo, ponderado por
antigüedad, ya sigue bien el nivel reciente; las temporadas nuevas tienen pocos
partidos y un `mu` propio solo añade ruido. Archivado en
`rechazado/exp5-nivel-goles-dinamico`.

## Experimentos 6, 7 y 8 — modelado del empate

**Punto de partida.** En desarrollo el empate ya está bien calibrado (predicho
24,9%, real 24,7%) y lo está dentro de cada tramo de goles esperados, de
paridad entre los equipos y de marcadores bajos: las diferencias quedan dentro
del ruido (±0.02 con 1.500–2.800 partidos por tramo; solo se separan los dos
extremos de goles esperados, con 109 y 257 partidos). Se esperaba poco, pero se
probaron las tres variantes del plan:

* **6. ρ dependiente de las λ**: `rho_i = rho + rho1·(log(λh·λa) − 0.9)`, ajustado
  junto con todo lo demás (con su gradiente analítico).
* **7. Inflación de la diagonal** (Karlis y Ntzoufras, 2003): los marcadores
  empatados se multiplican por `1 + θ`, con θ estimado por máxima
  verosimilitud en una segunda etapa, con las λ ya fijas.
* **8. Poisson bivariado con covarianza constante**: `X = A + C`, `Y = B + C`
  con A, B y C Poisson independientes; las medias de goles no cambian pero los
  dos marcadores quedan correlacionados. La covarianza se estima en una segunda
  etapa y sustituye a la corrección τ.

Las variantes 7 y 8 se estiman en dos etapas, no en conjunto con el resto: es
una aproximación (no es el MLE conjunto) que evita derivar el gradiente de la
normalización, y está documentada en el código.

**Resultado** (barrido sobre desarrollo, reajuste cada 28 días):

| variante | ΔRPS contra la base (ee) | LogLoss |
|---|---|---|
| 6. ρ(λ) | −0.00000 (0.00003) | 0.9744 |
| 7. diagonal | +0.00007 (0.00003) | 0.9746 |
| 8. covarianza | −0.00010 (0.00003) | 0.9741 |

La 8 se confirmó con reajuste cada 7 días y bootstrap (sin hiperparámetros que
elegir, así que no hay sesgo de selección más allá de haber probado tres
variantes):

| métrica | base | experimento 8 | diferencia (IC 95%) |
|---|---|---|---|
| RPS | 0.19743 | 0.19733 | −0.00010 [−0.00016, −0.00004] |
| LogLoss | 0.9734 | 0.9731 | −0.00029 [−0.00067, +0.00010] |
| Brier 1X2 | 0.5789 | 0.5787 | −0.00018 [−0.00040, +0.00005] |
| Brier +2.5 goles | 0.2477 | 0.2477 | −0.00003 [−0.00009, +0.00004] |
| Brier ambos marcan | 0.2488 | 0.2488 | +0.00003 [−0.00005, +0.00011] |
| ECE 1X2 | 0.0112 | 0.0099 | |
| ECE ambos marcan | 0.0111 | 0.0135 | |

**Decisión.** 6 y 7 rechazados. 8 **aceptado** por la regla del intervalo de
RPS, pero es una mejora de una décima de milésima que no se confirma en
LogLoss ni en Brier, y la calibración de ambos marcan empeora levemente. En
otras palabras: la hipótesis 1 (el empate está infravalorado) **queda
descartada**; la covarianza solo redistribuye algo de masa entre marcadores
sin cambiar la probabilidad de empate. El código de 6 y 7 quedó archivado en
la rama local `rechazado/exp6-empate-rho-lambda-diagonal`.

## Experimento 9 — sobredispersión (rechazado)

**Diagnóstico previo.** Con el método de momentos, el parámetro de
sobredispersión de los goles dados los λ del modelo (varianza = λ + α·λ²) es
α = −0.007 ± 0.023 para el local y +0.016 ± 0.030 para el visitante: compatible
con cero. La razón varianza/media es 0.99 y 1.02. La distribución de goles
totales del modelo tampoco se aparta de la real (P(0 goles) 7,3% contra 7,7%;
P(5 o más) 13,7% contra 13,4%).

**Prueba.** Binomial negativa para los goles de cada equipo, con α estimado por
máxima verosimilitud en una segunda etapa. Salió α = 0.0001, el límite inferior
permitido, es decir un Poisson, y el RPS es idéntico al de la base
(+0.00000, ee 0.00000). **Rechazado.** La mezcla de λ distintas entre partidos
ya produce la sobredispersión marginal que se ve en los datos; condicionada a
los λ no queda nada. El Weibull count no se probó: sirve sobre todo para
subdispersión, y α estimado es compatible con cero hacia los dos lados.
Archivado en `rechazado/exp9-binomial-negativa`.

## Experimento 10 — tiros como segunda señal (rechazado)

**Cobertura.** Los tiros y tiros a puerta están en el 99,99% de los 24.512
partidos (falta uno de Championship), en todas las temporadas, también en las
antiguas.

**Idea.** Los goles son una señal ruidosa de la calidad; los tiros a puerta
dan más información por partido. En la verosimilitud Poisson los goles entran
linealmente, así que se puede mezclar directamente: `y_obj = α·goles +
(1 − α)·xG_proxy`, con el proxy estimado en cada ajuste (solo con los partidos
de entrenamiento) por regresión de los goles sobre los tiros a puerta y los
demás tiros, por separado para local y visitante, y reescalado para conservar
la media. (Con un único juego de coeficientes el proxy del local salía en 1.81
goles contra 1.48 reales y habría sesgado la ventaja local.) La correlación
del proxy con los goles es 0.43 (local) y 0.44 (visitante).

| peso en los goles (α) | 0.9 | 0.75 | 0.5 | 0.25 |
|---|---|---|---|---|
| ΔRPS contra la base (ee) | −0.00008 (0.00005) | −0.00005 (0.00014) | +0.00045 (0.00028) | +0.00150 (0.00042) |

**Decisión: rechazado.** Con poco peso al proxy no se separa del ruido y con
más peso empeora de forma clara: los tiros no aportan información por encima de
los goles para predecir resultados. Archivado en
`rechazado/exp10-xg-proxy-tiros`.

## Experimentos 11 y 12 — reajuste de hiperparámetros y de la corrección de ascendidos

**11. `xi` y regularización.** Barrido sobre la estructura aceptada (reajuste
cada 28 días, diferencia de RPS contra el **modelo base**; la configuración
0.5 / 16 / bivariado con xi 0.0018 queda en −0.00030):

| variante sobre la configuración | ΔRPS contra la base (ee) |
|---|---|
| xi 0.0010 | +0.00037 (0.00022) |
| xi 0.0014 | −0.00008 (0.00015) |
| **xi 0.0018 (actual)** | **−0.00030 (0.00013)** |
| xi 0.0025 | −0.00038 (0.00017) |
| xi 0.0035 | −0.00009 (0.00027) |
| fuerza 0.25 / 1 (estilo 16) | −0.00028 / −0.00029 |
| estilo 8 / 64 (fuerza 0.5) | −0.00027 / −0.00033 |

El único candidato que se movía era xi 0.0025. Se confirmó con reajuste cada 7
días y bootstrap, contra la configuración con xi 0.0018: ΔRPS = −0.00013, IC
95% [−0.00036, +0.00010], con ECE 1X2 peor (0.0103 contra 0.0078). **No se
cambia.** El resto de los valores no distingue unos de otros.

**12. Corrección de recién ascendidos.** `CORRECCION_ASCENSO = (−0.043, −0.063)`
se había medido sobre equipo-temporadas de 2001 a 2026, es decir, **con datos de
las temporadas que ahora son el hold-out**. Se reestimó usando solo desarrollo
(`scripts/estimar_ascenso.py`; 66 equipo-temporadas, 4.724 observaciones de
goles), con Poisson y offset del propio modelo:

| | ataque | defensa |
|---|---|---|
| constante actual | −0.043 | −0.063 |
| reestimada, solo desarrollo | −0.062 ± 0.039 | −0.077 ± 0.031 |

La actual cae dentro del intervalo de la reestimada. En el backtest (reajuste
cada 28 días, configuración final): sin corrección, +0.00016 (ee 0.00014); con la
reestimada, +0.00005 (ee 0.00004); con una corrección débil (−0.02, −0.03),
+0.00002 (ee 0.00007). **Se conserva la constante.** Efecto: la corrección entera
vale menos de dos décimas de milésima de RPS, así que el pequeño contacto de la
constante original con el hold-out no puede mover el resultado final de forma
apreciable.

## Configuración final (fila 13)

Fuerza 0.5, estilo 16, Poisson bivariado, xi 0.0018, corrección de ascenso
sin cambios. Es la combinación de los experimentos 2 y 8: la suma de sus
efectos individuales (−0.00023 y −0.00010) casi coincide con el efecto de la
combinación (−0.00029), es decir, no se pisan.

| métrica | base (fila 1) | final (fila 13) | diferencia (IC 95%) |
|---|---|---|---|
| RPS | 0.19743 | 0.19714 | −0.00029 [−0.00055, −0.00004] |
| LogLoss | 0.9734 | 0.9722 | −0.00114 [−0.00207, −0.00021] |
| Brier 1X2 | 0.5789 | 0.5782 | −0.00069 [−0.00130, −0.00009] |
| Brier +2.5 goles | 0.2477 | 0.2470 | −0.00075 [−0.00120, −0.00031] |
| Brier ambos marcan | 0.2488 | 0.2485 | −0.00034 [−0.00072, +0.00005] |
| ECE 1X2 | 0.0112 | 0.0078 | |
| ECE +2.5 goles | 0.0294 | 0.0168 | |
| ECE ambos marcan | 0.0111 | 0.0085 | |
| modelo − mercado pre-partido, RPS | +0.0032 [+0.0022, +0.0042] | +0.0029 [+0.0020, +0.0039] | |
| modelo − mercado de cierre, RPS | +0.0046 [+0.0030, +0.0062] | +0.0044 [+0.0028, +0.0060] | |

Honestidad sobre el resultado: se pasó de +0.0032 a +0.0029 contra el mercado,
sin llegar a la meta de +0.002. Dos de los tres hiperparámetros de la
configuración (0.5 y 16) y la decisión de probar tres variantes del empate se
tomaron mirando estas mismas temporadas, así que el hold-out va a mostrar una
mejora menor o nula.

## Fase 3 — calibración post-hoc y combinación con el mercado (rechazadas)

Todo es walk-forward por temporada: la corrección de cada temporada se ajusta
solo con las predicciones (ya fuera de muestra) y los resultados de las
temporadas anteriores. Se necesitan 3 temporadas de pasado, así que se evalúan
7.220 de los 8.318 partidos. `scripts/analizar_postproceso.py` lo reproduce.

| qué | modelo base | modelo final |
|---|---|---|
| **Temperatura 1X2**, ΔRPS | −0.00027 [−0.00058, +0.00004] | +0.00002 [−0.00011, +0.00015] |
| ECE 1X2 antes → después | 0.0118 → 0.0076 | 0.0081 → 0.0083 |
| **Platt +2.5**, ΔBrier | −0.00034 [−0.00123, +0.00054] | −0.00001 [−0.00056, +0.00052] |
| ECE +2.5 antes → después | 0.0263 → 0.0107 | 0.0171 → 0.0093 |
| **Isotónica +2.5**, ΔBrier | −0.00057 [−0.00134, +0.00021] | +0.00011 [−0.00043, +0.00063] |
| **Platt ambos marcan**, ΔBrier | −0.00017 [−0.00058, +0.00026] | +0.00011 [−0.00015, +0.00036] |
| **Isotónica ambos marcan**, ΔBrier | −0.00011 [−0.00043, +0.00021] | **+0.00063 [+0.00004, +0.00123]** (empeora) |

Lectura: sobre el modelo base, la calibración hubiera dado una mejora pequeña y
no demostrable; las correcciones estructurales (experimentos 2 y 8) ya capturan
lo que corregía, y sobre el modelo final la temperatura no hace nada. En los
mercados de goles el ECE sí baja con Platt, pero el Brier no se mueve: se
estaría acomodando la forma de la curva sin ganar poder de predicción.

**Mezcla con el mercado** (regresión logística condicional entre las
probabilidades del modelo y las del mercado, 1X2; y logit para +2.5):

| | modelo base | modelo final |
|---|---|---|
| Cuota pre-partido (6.840 partidos): peso del modelo / del mercado | 0.12 / 0.93 | 0.14 / 0.91 |
| RPS: mezcla / mercado | 0.1934 / 0.1932 | 0.1934 / 0.1932 |
| mezcla − mercado, RPS | +0.00019 [−0.00008, +0.00045] | +0.00019 [−0.00009, +0.00047] |
| mezcla − modelo solo, RPS | −0.00317 [−0.00419, −0.00215] | −0.00293 [−0.00391, −0.00197] |
| Cuota de cierre (3.040): peso del modelo | 0.09 | 0.06 |
| mezcla − cierre, RPS | +0.00035 [+0.00009, +0.00060] | +0.00035 [+0.00012, +0.00059] |
| +2.5 goles: peso del modelo en el logit | −0.03 | 0.01 |
| mezcla − mercado, Brier (+2.5) | +0.00030 [+0.00009, +0.00052] | +0.00030 [+0.00007, +0.00053] |

**Conclusión: el modelo no aporta información que el mercado no tenga.** Con la
cuota de cierre el peso óptimo del modelo es ≈ 0.06 (en algunas temporadas,
negativo) y mezclar empeora de forma demostrable; con la pre-partido es ≈ 0.14
y la mezcla empata con el mercado, no lo supera. En los totales de goles el
peso del modelo es 0.0. La mezcla sí mejora al modelo solo (−0.003 de RPS), y
eso es lo único que dice: que el mercado es mejor, no que se pueda sumar algo.
Ninguna de las correcciones se adopta; no entran en `predecir.py`.

**Cuotas de más/menos 2.5 goles.** Se usaron para medir el mercado de totales:
Brier del mercado 0.2445 contra 0.2463 del modelo final (ECE 0.005 contra
0.017). Es la mayor distancia que queda entre el modelo y el mercado en
términos de calibración.

## Evaluación final en el hold-out (2023/24 a 2025/26)

Hecha **una sola vez**, con la configuración de la fila 13 congelada de
antemano (`scripts/evaluacion_final.py`; informe completo en
[holdout_final.md](holdout_final.md)). 1.140 partidos, todos con cuota.

| | RPS | LogLoss | Brier | acierto | ECE 1X2 |
|---|---|---|---|---|---|
| modelo base | 0.2027 | 0.9875 | 0.5887 | 52,2% | 0.0132 |
| **modelo final** | **0.2026** | 0.9869 | 0.5886 | 52,2% | 0.0177 |
| mercado, cuota pre-partido | 0.1955 | 0.9654 | 0.5744 | 54,0% | 0.0144 |
| mercado, cuota de cierre | 0.1940 | 0.9603 | 0.5704 | 54,7% | 0.0084 |
| azar | 0.2370 | 1.0986 | 0.6667 | — | — |

| comparación | RPS | LogLoss | Brier |
|---|---|---|---|
| final − base | −0.0002 [−0.0008, +0.0005] | −0.0005 [−0.0027, +0.0017] | −0.0001 [−0.0015, +0.0014] |
| final − mercado pre-partido | +0.0071 [+0.0042, +0.0100] | +0.0215 [+0.0126, +0.0306] | +0.0142 [+0.0080, +0.0205] |
| final − mercado de cierre | +0.0086 [+0.0054, +0.0118] | +0.0266 [+0.0166, +0.0367] | +0.0182 [+0.0113, +0.0251] |
| base − mercado pre-partido | +0.0072 [+0.0043, +0.0102] | | |

Por temporada (RPS): 2023/24 base 0.1896, final 0.1882, mercado 0.1832;
2024/25 base 0.2060, final 0.2056, mercado 0.1975; 2025/26 base 0.2126, final
0.2139, mercado 0.2060. La mejora sobre la base cambia de signo según la
temporada.

**Resultado.**

1. **La mejora de desarrollo no se confirmó.** −0.0002 de RPS con un intervalo
   que incluye cero (en desarrollo era −0.0003 con un intervalo que no lo
   incluía). Como se anticipó al cerrar la fila 13, los valores elegidos mirando
   las mismas temporadas inflaban el efecto. La configuración final no es peor
   que la base, y tampoco se puede decir que sea mejor.
2. **La brecha con el mercado es más grande que en desarrollo**: +0.0071
   [+0.0042, +0.0100] contra +0.0029. La meta de quedar a menos de +0.002 **no se
   alcanzó**. La base está igual de lejos (+0.0072), de modo que no es un efecto
   de las correcciones: el modelo (y el mercado) rinden distinto en estas
   temporadas; el mercado se separó más.
3. **Calibración.** Dos desvíos presentes en el modelo base y en el final: los
   goles se subestiman (más de 2.5: predicho 56,0%, real 58,8%; ambos marcan:
   54,5% contra 58,3%, ECE 0.0425) y los empates también (22,4% contra 24,5%).
   En desarrollo ninguno aparecía. El Poisson bivariado reparte algo mejor los
   marcadores pero no corrige el nivel.
4. **Calibrar o mezclar con el mercado no habría ayudado**: la temperatura
   empeora el ECE (0.0177 → 0.0201); Platt baja el ECE de +2.5 goles (0.031 →
   0.027) sin mover el Brier de forma demostrable; el peso del modelo en la
   mezcla con el mercado es 0.075 (−0.002 contra el cierre) y la mezcla es peor
   que el mercado solo (+0.0004 [+0.0000, +0.0007]).

## Qué hipótesis de partida quedaron confirmadas

| hipótesis | veredicto | dónde |
|---|---|---|
| 1. El empate está infravalorado | Descartada en desarrollo (24,9% predicho, 24,7% real; plano por tramos). En el hold-out hay una subestimación de ~2 puntos (22,4 contra 24,5), pero es la misma en el modelo base y en todas las variantes de empate probadas; ninguna la corrige | exp. 6–8 |
| 2. Goles y ventaja local sobreestimados | Descartada: el sesgo medio de goles es ~0 en desarrollo y de signo contrario en el hold-out (se subestiman); la ventaja local variable no mejora | exp. 3–5 |
| 3. Mala calibración en los extremos | Confirmada en desarrollo y corregida en parte por la regularización separada (ECE 0.0112 → 0.0078); en el hold-out el ECE 1X2 del modelo final (0.0177) es peor que el del base (0.0132) | exp. 2 |

## Lo que se aprendió

* El modelo Dixon–Coles ya está cerca de lo que se puede sacar de resultados y
  tiros: ninguna variante estructural (ventaja, nivel de goles, empate,
  sobredispersión, tiros) mejoró de forma sustancial. Lo único que se movió algo
  fue encoger más la diferencia entre ataque y defensa.
* La distancia con el mercado se explica por información que el modelo no tiene
  (alineaciones, lesiones, calendario); con las señales disponibles no hay
  nada que sumar al mercado (peso del modelo ≈ 0.07 en la mezcla).
* Medir en hold-out importó: la mejora de desarrollo (−0.0003) no se sostuvo, y
  la distancia con el mercado era más del doble que la medida en desarrollo.

## Seguimiento en vivo 2026/27: veredicto sobre H1 (fila 17)

**Pregunta.** El RPS en vivo pasó de ~0.20 (68 partidos de la hoja, método
anterior) a ~0.24 (27 partidos, método nuevo). ¿Por qué: modelo, muestra o
transcripción? Las reglas de lectura se fijaron antes de mirar
(`docs/PLAN_v2.md`, T-A4). D-01 prohíbe decidir cambios de modelo con estos
partidos: esto es un diagnóstico.

**Datos.** Base actualizada el 2026-12-06 (Premier hasta el 2026-12-03). De los
27 partidos jugados del bloque nuevo, 20 tienen resultado en la base; los 7 del
05-dic solo en la hoja. Se da la cifra con los 20 de la base (S7: manda la base)
y, como sensibilidad, con los 27 tomando de la hoja esos 7 resultados. El
contrafactual (`scripts/contrafactual_2026.py`) rehace cada predicción con la
configuración base (`CONFIG_BASE`) y la final (`DixonColes()`), con los datos
anteriores al día siguiente de la predicción.

| | v1 (68, hoja-manual-v1) | bloque nuevo, 20 (base) | bloque nuevo, 27 (sensibilidad) | temporada 2026/27 (130) |
|---|---|---|---|---|
| RPS registrado | 0.1996 | 0.2464 ¹ | 0.2407 | — |
| RPS mercado pre-partido, mismos partidos | 0.2010 | 0.2476 | 0.2437 | 0.2078 |
| RPS contrafactual base / final | 0.1991 ² / — | 0.2398 / 0.2462 | 0.2346 / 0.2406 | 0.2055 / 0.2077 |
| final − base (IC 95%) | — | +0.0064 [−0.0002, +0.0140] | +0.0060 [+0.0000, +0.0124] | +0.0022 [−0.0005, +0.0050] |
| final − mercado (IC 95%) | — | −0.0014 [−0.0218, +0.0175] | −0.0031 [−0.0194, +0.0113] | −0.0001 [−0.0074, +0.0068] |
| dif. media absoluta 1X2 base/final | — | 1.24 puntos | 1.22 puntos | 1.43 puntos |
| L/E/V real | 39.7 / 30.9 / 29.4% | 40.0 / 30.0 / 30.0% | empates 33.3% | 43.1 / 28.5 / 28.5% |
| L/E/V predicho (final) | 45.3 / 24.0 / 30.7% ³ | 44.2 / 23.7 / 32.1% | — | 44.3 / 23.2 / 32.5% |

¹ Media de las dos versiones automáticas: 0.2383 (10, 21–23 nov) y 0.2544 (10,
27–29 nov), de `predecir.py evaluar`. ² Contrafactual base regenerado sobre los
68 partidos de v1 (el registrado es 0.1996; diferencia −0.0005
[−0.0012, +0.0002]). ³ Lo registrado en la hoja, generado por el código
anterior.

**Aplicación literal de las reglas.**

- **Transcripción: no.** La auditoría de T-A2 encuentra 0 diferencias de más de
  1 punto entre el bloque nuevo de la hoja y el registro automático (máximo
  0,05 puntos). El único error de la hoja es un resultado (Coventry–Hull 1-0
  en vez de 0-1), que mueve el RPS de v1 de 0.1996 a 0.1941 en la hoja, pero
  no en la base.
- **Muestra: sí, y es lo principal.** Del bloque v1 al nuevo, el RPS
  registrado sube +0.041 (0.1996 → 0.2407) y el del mercado, en los mismos
  partidos, +0.043 (0.2010 → 0.2437). El modelo queda igual de cerca del
  mercado en los dos bloques (−0.0014 y −0.0030). La parte de la regla que
  pide que final − base cruce el cero se cumple con los 20 de la base y no
  con los 27 (por 0.00002).
- **Modelo: al límite.** La diferencia media absoluta es 1.2 puntos, por
  debajo de los 3. El IC de final − base en los 27 queda por encima de cero
  por 0.00002; con los 20 de la base cruza el cero. Magnitud: unos +0.006, la
  séptima parte de la subida. En toda la temporada (130 partidos) el signo es
  el mismo y no se separa del ruido (+0.0022 [−0.0005, +0.0050]).

**Conclusión.** La subida del RPS en vivo es sobre todo de la muestra: las
jornadas de noviembre y diciembre fueron difíciles también para el mercado. El
cambio de modelo puede explicar una parte pequeña (~+0.006 de +0.041), en el
límite del ruido. Esto no prueba que el modelo final sea peor que el base: en
el backtest de desarrollo y en el hold-out se compararon con miles de
partidos, y aquí son 27. La pregunta se reevalúa con datos limpios según D-01
(configuraciones congeladas, ≥ 100 partidos comunes).

**Hallazgo de proceso.** Las 10 predicciones registradas el 05-dic se
reproducen exactamente (0,00 puntos) solo si se ajusta con la base tal como
estaba ese día: Premier hasta el 23-nov y Championship hasta el 29-nov.
Faltaban dos jornadas de Premier (27–29 nov y 1–3 dic) porque no se había
corrido `actualizar_resultados.py`. Con los datos completos, cuatro
probabilidades cambian entre 1.0 y 1.7 puntos. Queda como propuesta pendiente
(fuera del alcance de T-B2 tal como está escrita): que `--all` avise si la base
no tiene resultados de partidos ya jugados.

## Fase C (plan v2) — protocolo de origen móvil

Protocolo (D-01 de `docs/DECISIONS.md`): para cada temporada S de 2018/19 a
2025/26 se elige el candidato con mejor RPS en 2002/03 … S − 1 (solo partidos
comunes a todos los candidatos; empate → configuración actual) y se puntúa S
con él. Las predicciones son walk-forward (Premier + Championship para
entrenar, solo Premier puntúa, corrección de ascenso). Aceptación: IC 95% de
procedimiento − actual en el agregado entero por debajo de cero. Cribado con
reajuste cada 28 días; confirmación con 7. Script: `scripts/origen_movil.py`
(caché en `resultados/origen_movil/`).

Limitación (H-9 de `docs/auditoria_v2.md`): `CORRECCION_ASCENSO` se estimó con
2001–2026 y se aplica a todas las temporadas, así que no cumple a la letra la
regla de cero fuga. Es la misma para todos los candidatos, y quitarla mueve el
RPS 0.00016 (fila 12): no cambia ninguna decisión.

### Línea base (fila 18)

`python scripts/origen_movil.py --experimento linea-base --candidato actual: --refit 7 --procesos 4`
(y lo mismo con `--refit 28`). Datos: 24.578 partidos hasta 2026-12-03.

| temporada | n | RPS actual (7) | RPS actual (28) | mercado pre | cierre |
|---|---|---|---|---|---|
| 2018/19 | 380 | 0.1865 | 0.1871 | 0.1852 | 0.1847 |
| 2019/20 | 380 | 0.1993 | 0.1993 | 0.1988 | 0.1985 |
| 2020/21 | 380 | 0.2175 | 0.2177 | 0.2139 | 0.2113 |
| 2021/22 | 380 | 0.1921 | 0.1930 | 0.1887 | 0.1889 |
| 2022/23 | 380 | 0.2088 | 0.2103 | 0.1992 | 0.1974 |
| 2023/24 | 380 | 0.1882 | 0.1887 | 0.1832 | 0.1801 |
| 2024/25 | 380 | 0.2056 | 0.2060 | 0.1975 | 0.1962 |
| 2025/26 | 380 | 0.2139 | 0.2147 | 0.2060 | 0.2057 |
| **agregado** | 3.040 | **0.2015** | 0.2021 | 0.1966 | 0.1954 |

- Contra el mercado (reajuste 7): pre-partido +0.0049 [+0.0031, +0.0068];
  cierre +0.0061 [+0.0041, +0.0082]. Con reajuste 28: +0.0055 y +0.0067.
- ECE (reajuste 7): 1X2 0.0063, +2.5 0.0189, ambos marcan 0.0206.
- Tiempo de pared (4 procesos): 3.4 min con reajuste 7 y 1.5 min con 28, por
  candidato. Un experimento de 10 candidatos cuesta ~15 min de cribado.
- El modelo pierde contra el mercado pre-partido en las 8 temporadas (reajuste
  7): +0.0013, +0.0005, +0.0036, +0.0034 de 2018/19 a 2021/22 y +0.0096,
  +0.0050, +0.0081, +0.0079 de 2022/23 a 2025/26. La brecha es mayor en las
  cuatro últimas.


### Dos escalas de tiempo (fila 19, T-C1) — rechazado

Hipótesis: el nivel de goles de cada liga y la ventaja de local cambian más
rápido que la fuerza de los equipos. Ajuste en dos etapas: la etapa 1 es el
ajuste actual completo (pesos con `xi` = 0.0018); la etapa 2 reestima solo
`mu` por liga y la ventaja con pesos `exp(-xi_nivel·días)`, con ataque,
defensa y ρ fijos y un ridge `regularizacion_nivel` que ancla a la etapa 1.
Gradiente analítico comprobado contra diferencias finitas. A diferencia de 3 y
5, el decaimiento es continuo en días y no hay parámetros por temporada.

`python scripts/origen_movil.py --experimento dos-escalas --candidato actual: --candidato xn0.004_r1:xi_nivel=0.004,regularizacion_nivel=1 …`
(los 9 de la rejilla), con `--refit 28` (cribado, 11.8 min) y `--refit 7`
(confirmación, 30.1 min), 4 procesos.

| temporada | n | RPS proc. (7) | RPS actual (7) | elegido (7) | elegido (28) | mercado pre | cierre |
|---|---|---|---|---|---|---|---|
| 2018/19 | 380 | 0.1865 | 0.1865 | actual | actual | 0.1852 | 0.1847 |
| 2019/20 | 380 | 0.1993 | 0.1993 | actual | actual | 0.1988 | 0.1985 |
| 2020/21 | 380 | 0.2175 | 0.2175 | actual | actual | 0.2139 | 0.2113 |
| 2021/22 | 380 | 0.1921 | 0.1921 | actual | actual | 0.1887 | 0.1889 |
| 2022/23 | 380 | 0.2088 | 0.2088 | actual | actual | 0.1992 | 0.1974 |
| 2023/24 | 380 | 0.1882 | 0.1882 | actual | actual | 0.1832 | 0.1801 |
| 2024/25 | 380 | 0.2059 | 0.2056 | xn0.004_r100 | actual | 0.1975 | 0.1962 |
| 2025/26 | 380 | 0.2139 | 0.2139 | actual | actual | 0.2060 | 0.2057 |
| **agregado** | 3.040 | **0.2015** | 0.2015 | | | 0.1966 | 0.1954 |

- Procedimiento − actual (reajuste 7): +0.0000 [−0.0000, +0.0001]; subtotal
  2018/19–2022/23 +0.0000 [+0.0000, +0.0000]; 2023/24–2025/26 +0.0001
  [−0.0000, +0.0002]. Con reajuste 28: +0.0000 [+0.0000, +0.0000] en todo.
- Contra el mercado (7): pre-partido +0.0050 [+0.0031, +0.0068]; cierre
  +0.0062 [+0.0041, +0.0082].
- ECE del procedimiento (7): 1X2 0.0064, +2.5 0.0217, ambos marcan 0.0216
  (actual: 0.0063, 0.0189, 0.0206).
- Configuración que se elegiría para 2026/27: `actual`.
- RPS medio de cada candidato por tramo (reajuste 7; el procedimiento solo
  mira la ventana anterior a cada temporada):

  | candidato | 2002/03–2017/18 | 2018/19–2025/26 | 2023/24–2025/26 |
  |---|---|---|---|
  | actual | 0.19578 | 0.20151 | 0.20259 |
  | xn0.004_r1 / r10 | 0.19585 | 0.20144 | 0.20268 |
  | xn0.004_r100 | 0.19583 | 0.20145 | 0.20266 |
  | xn0.008_r1 | 0.19599 | 0.20148 | 0.20278 |
  | xn0.008_r10 | 0.19597 | 0.20147 | 0.20276 |
  | xn0.008_r100 | 0.19587 | 0.20145 | 0.20269 |
  | xn0.016_r1 | 0.19626 | 0.20165 | 0.20289 |
  | xn0.016_r10 | 0.19616 | 0.20161 | 0.20285 |
  | xn0.016_r100 | 0.19589 | 0.20149 | 0.20269 |

- Decisión: **rechazado** por D-01 (el IC cruza el cero). Mirado a posteriori,
  `xi_nivel` = 0.004 rebaja 0.00007 el RPS de 2018/19–2025/26, pero lo hace en
  2018/19–2022/23 y empeora 2023/24–2025/26, y el procedimiento no podía verlo
  antes de cada temporada: no es una mejora utilizable. Más `xi_nivel` empeora
  en todos los tramos; el ridge entre 1 y 10 casi no cambia nada (la suma de
  pesos de la etapa 2 es de miles de partidos).

### Ponderación temporal mixta (fila 20, T-C2) — aceptado

Hipótesis: una parte del peso con memoria corta sigue la forma dentro de la
temporada sin perder la memoria larga. Peso de cada partido:
`w·exp(−xi_corto·d) + (1 − w)·exp(−xi·d)`, con `w = peso_corto` y `xi` = 0.0018.
La verosimilitud y el gradiente son los de siempre (los pesos no dependen de
θ); `_ajustar_covarianza` sigue usando el umbral `peso > 0.05`, ahora sobre el
peso combinado.

`python scripts/origen_movil.py --experimento peso-mixto --candidato actual: --candidato w0.1_xc0.006:peso_corto=0.1,xi_corto=0.006 …`
(los 9 de la rejilla), con `--refit 28` (cribado, 11.2 min) y `--refit 7`
(confirmación, 27.5 min), 4 procesos.

| temporada | n | RPS proc. (7) | RPS actual (7) | elegido (7) | elegido (28) | mercado pre | cierre |
|---|---|---|---|---|---|---|---|
| 2018/19 | 380 | 0.1865 | 0.1865 | w0.5_xc0.025 | w0.25_xc0.006 | 0.1852 | 0.1847 |
| 2019/20 | 380 | 0.1993 | 0.1993 | w0.5_xc0.025 | w0.25_xc0.006 | 0.1988 | 0.1985 |
| 2020/21 | 380 | 0.2171 | 0.2175 | w0.5_xc0.025 | w0.25_xc0.006 | 0.2139 | 0.2113 |
| 2021/22 | 380 | 0.1925 | 0.1921 | w0.5_xc0.006 | w0.5_xc0.006 | 0.1887 | 0.1889 |
| 2022/23 | 380 | 0.2065 | 0.2088 | w0.5_xc0.006 | w0.25_xc0.006 | 0.1992 | 0.1974 |
| 2023/24 | 380 | 0.1887 | 0.1882 | w0.5_xc0.006 | w0.5_xc0.006 | 0.1832 | 0.1801 |
| 2024/25 | 380 | 0.2042 | 0.2056 | w0.5_xc0.006 | w0.5_xc0.006 | 0.1975 | 0.1962 |
| 2025/26 | 380 | 0.2127 | 0.2139 | w0.5_xc0.006 | w0.5_xc0.006 | 0.2060 | 0.2057 |
| **agregado** | 3.040 | **0.2009** | 0.2015 | | | 0.1966 | 0.1954 |

- Procedimiento − actual (reajuste 7): **−0.0006 [−0.0010, −0.0002]**;
  subtotal 2018/19–2022/23 −0.0005 [−0.0009, −0.0000]; 2023/24–2025/26
  −0.0007 [−0.0014, −0.0000]. Con reajuste 28 (cribado): −0.0003
  [−0.0006, +0.0000]; subtotales −0.0001 y −0.0005.
- Contra el mercado (7): pre-partido +0.0044 [+0.0027, +0.0061]; cierre
  +0.0056 [+0.0037, +0.0075]. La brecha con el mercado baja de +0.0049 a
  +0.0044, pero sigue ahí.
- ECE del procedimiento (7): 1X2 0.0091, +2.5 0.0155, ambos marcan 0.0183
  (actual: 0.0063, 0.0189, 0.0206). Empeora la calibración 1X2 y mejora la de
  goles.
- Configuración que se elegiría para 2026/27: `peso_corto` = 0.5,
  `xi_corto` = 0.006 (semivida ≈ 116 días).
- RPS medio de cada candidato por tramo (reajuste 7):

  | candidato | 2002/03–2017/18 | 2018/19–2025/26 | 2023/24–2025/26 |
  |---|---|---|---|
  | actual | 0.19578 | 0.20151 | 0.20259 |
  | w0.1_xc0.006 | 0.19575 | 0.20139 | 0.20246 |
  | w0.1_xc0.012 | 0.19575 | 0.20141 | 0.20247 |
  | w0.1_xc0.025 | 0.19575 | 0.20144 | 0.20251 |
  | w0.25_xc0.006 | 0.19571 | 0.20120 | 0.20225 |
  | w0.25_xc0.012 | 0.19571 | 0.20124 | 0.20227 |
  | w0.25_xc0.025 | 0.19572 | 0.20132 | 0.20236 |
  | w0.5_xc0.006 | 0.19570 | 0.20086 | 0.20188 |
  | w0.5_xc0.012 | 0.19570 | 0.20090 | 0.20185 |
  | w0.5_xc0.025 | 0.19568 | 0.20105 | 0.20202 |

- Decisión: **aceptado** por D-01 (el IC queda entero por debajo de cero con
  la confirmación). Los nueve candidatos mejoran a la configuración actual en
  todos los tramos, y más cuanto mayor es `peso_corto`. La opción queda en el
  código, **inactiva por defecto** (`peso_corto` = 0); qué configuración se
  registra en vivo se decide en T-D1 (D-05).
- Observaciones, sin actuar sobre ellas: la elección cae en el borde de la
  rejilla (`peso_corto` máximo y `xi_corto` mínimo), así que la rejilla no
  acota el óptimo; ampliarla ahora sería elegir mirando la evaluación. Con
  `peso_corto` = 0.5 y `xi_corto` = 0.006 el peso de un partido de hace un
  año es 0.06 + 0.26 ≈ 0.32 (0.52 en la configuración actual): la memoria
  efectiva se acorta, algo cercano a subir `xi`, que es lo que explora T-C5
  (se ejecuta porque T-C2 se aceptó).

### Empate reciente (fila 21, T-C3) — no ejecutado por condición

La ficha exige, **antes** de escribir código, que con la configuración actual
el sesgo `proporción real de empates − probabilidad media de empate predicha`
sea positivo en al menos 6 de las 7 temporadas 2019/20–2025/26, con el IC 95%
del sesgo agrupado (bootstrap por partido, 10.000, semilla 20261115) entero
por encima de 0, y positivo también en los partidos de la hoja de T-A3.
Detalles de la línea base (fila 18, `resultados/origen_movil/`):

| temporada | n | empates reales | empate predicho (7) | sesgo (7) | sesgo (28) |
|---|---|---|---|---|---|
| 2019/20 | 380 | 0.2421 | 0.2331 | +0.0090 | +0.0087 |
| 2020/21 | 380 | 0.2184 | 0.2345 | −0.0161 | −0.0162 |
| 2021/22 | 380 | 0.2316 | 0.2322 | −0.0006 | −0.0012 |
| 2022/23 | 380 | 0.2289 | 0.2292 | −0.0002 | −0.0003 |
| 2023/24 | 380 | 0.2158 | 0.2237 | −0.0079 | −0.0090 |
| 2024/25 | 380 | 0.2447 | 0.2173 | +0.0274 | +0.0275 |
| 2025/26 | 380 | 0.2737 | 0.2317 | +0.0420 | +0.0426 |
| **agrupado** | 2.660 | | | **+0.0077 [−0.0086, +0.0235]** | +0.0074 [−0.0088, +0.0233] |

- T-A3 (`resultados/contrafactual_2026.csv`, configuración final, partidos de
  la hoja con resultado en la base): 88 partidos, no los 95 de la ficha (los
  7 del 05-dic no tienen resultado en la base hasta el 03-dic); empates
  reales 30.7%, predichos 23.0%, sesgo +0.0772: esta parte sí se cumple.
- Positivos: 3 de 7; el IC agrupado cruza el cero. **La condición no se
  cumple**: T-C3 no se ejecuta y no se escribe código. El exceso de empates
  de 2024/25, 2025/26 y del inicio de 2026/27 es real pero reciente; con tres
  temporadas no hay base para un parámetro que lo siga, y el experimento 7
  (diagonal inflada con todos los datos) ya empeoraba.

### Descanso entre partidos de liga (fila 22, T-C4) — rechazado

Hipótesis: los días de descanso explican algo de los goles. Para cada partido,
días desde el partido de liga anterior de cada equipo, calculados **solo con
las fechas del calendario** (sin partido anterior en 30 días → 10).
Covariable `z = (clip(días, 3, 10) − 7) / 7`; un parámetro β al final de θ:
`log λ_local += β·(z_local − z_visitante)` y `log λ_visitante −= β·(…)`, con
`½·ridge·β²`, |β| ≤ 0.3 y gradiente analítico comprobado. Limitación: la base
solo tiene Premier y Championship (sin copas ni Europa), así que el descanso
medido es el de liga y sobrestima el real de los equipos con Europa.

`python scripts/origen_movil.py --experimento descanso --candidato actual: --candidato r1:regularizacion_descanso=1 --candidato r10:regularizacion_descanso=10 --candidato r100:regularizacion_descanso=100`
con `--refit 28` (4.1 min) y `--refit 7` (10.3 min), 4 procesos.

- El procedimiento elige `actual` en las 8 temporadas con los dos reajustes:
  RPS 0.2015 (7) y 0.2021 (28), idénticos a la línea base; procedimiento −
  actual +0.0000 [+0.0000, +0.0000]; contra el mercado pre-partido +0.0049
  [+0.0031, +0.0068], cierre +0.0061 [+0.0041, +0.0082]; ECE iguales a la
  fila 18 (1X2 0.0063, +2.5 0.0189, ambos marcan 0.0206). Con reajuste 28 el
  procedimiento elegiría `r100` para 2026/27; con 7, `actual`.
- RPS medio de cada candidato por tramo (reajuste 7):

  | candidato | 2002/03–2017/18 | 2018/19–2025/26 | 2023/24–2025/26 |
  |---|---|---|---|
  | actual | 0.19578 | 0.20151 | 0.20259 |
  | r1 | 0.19583 | 0.20148 | 0.20221 |
  | r10 | 0.19582 | 0.20148 | 0.20223 |
  | r100 | 0.19580 | 0.20148 | 0.20234 |

- Con todos los datos (hasta 2026-12-03): β = −0.095 (ridge 1), −0.088 (10),
  −0.052 (100): más descanso relativo, **menos** goles relativos, al revés de
  la hipótesis. Reparto del descanso medido: ≤ 3 días 20.8%, 4–5 20.1%, 6–8
  40.7%, ≥ 9 18.5%.
- Decisión: **rechazado** por D-01. Observación, sin actuar sobre ella: el
  descanso empeora 2002/03–2017/18 y mejora 2023/24–2025/26 (−0.0004), el
  patrón de "mejora solo reciente" que D-01 no permite adoptar; y el signo de
  β apunta a un confusor (calendario de copas y Europa que la base no tiene)
  más que a un efecto del descanso.

### Reajuste de `xi` y de la fuerza (fila 23, T-C5) — sin cambios

Rejilla `xi` ∈ {0.0014, 0.0018, 0.0025} × `regularizacion` ∈ {0.25, 0.5, 1} con
estilo 16, `peso_corto` = 0.5 y `xi_corto` = 0.006 fijos, más la configuración
actual: 10 candidatos. `scripts/origen_movil.py --experimento reajuste` con
`--refit 28` (6.3 min, con 5 corridas en caché) y `--refit 7` (23.9 min, con
2), 4 procesos, sobre la copia de la base del 2026-12-06 para que los datos
sean los de la fila 20.

| temporada | RPS proc. (7) | RPS actual (7) | elegido (7) | elegido (28) |
|---|---|---|---|---|
| 2018/19 | 0.1867 | 0.1865 | xi0.0014_f0.5 | xi0.0014_f0.5 |
| 2019/20 | 0.1992 | 0.1993 | xi0.0014_f0.5 | xi0.0014_f0.5 |
| 2020/21 | 0.2167 | 0.2175 | xi0.0018_f0.5 | xi0.0014_f0.5 |
| 2021/22 | 0.1925 | 0.1921 | xi0.0018_f0.5 | xi0.0018_f0.5 |
| 2022/23 | 0.2069 | 0.2088 | xi0.0018_f0.25 | xi0.0014_f0.25 |
| 2023/24 | 0.1887 | 0.1882 | xi0.0018_f0.5 | xi0.0018_f0.5 |
| 2024/25 | 0.2042 | 0.2056 | xi0.0018_f0.5 | xi0.0018_f0.25 |
| 2025/26 | 0.2131 | 0.2139 | xi0.0018_f0.25 | xi0.0018_f0.25 |
| **agregado** | **0.2010** | 0.2015 | | |

- Procedimiento − actual (7): −0.0005 [−0.0009, −0.0001]; subtotales
  2018/19–2022/23 −0.0005 [−0.0009, −0.0000] y 2023/24–2025/26 −0.0006
  [−0.0013, +0.0001]. Con reajuste 28: −0.0002 [−0.0005, +0.0001].
- Contra el mercado (7): pre-partido +0.0044 [+0.0027, +0.0061]; cierre
  +0.0056 [+0.0037, +0.0075].
- ECE (7): 1X2 0.0099, +2.5 0.0161, ambos marcan 0.0180.
- Contra la fila 20, criterio fijado antes de ver los resultados (sustituirla
  solo si el IC queda entero por debajo de cero): +0.00005 [−0.00011,
  +0.00020] con reajuste 7 y +0.00007 [−0.00006, +0.00020] con 28.
- RPS medio de cada candidato por tramo (reajuste 7):

  | candidato | 2002/03–2017/18 | 2018/19–2025/26 | 2023/24–2025/26 |
  |---|---|---|---|
  | actual | 0.19578 | 0.20151 | 0.20259 |
  | xi0.0014_f0.25 | 0.19570 | 0.20130 | 0.20252 |
  | xi0.0014_f0.5 | 0.19568 | 0.20130 | 0.20254 |
  | xi0.0014_f1 | 0.19570 | 0.20135 | 0.20261 |
  | xi0.0018_f0.25 | 0.19573 | 0.20084 | 0.20183 |
  | xi0.0018_f0.5 | 0.19570 | 0.20086 | 0.20188 |
  | xi0.0018_f1 | 0.19573 | 0.20095 | 0.20204 |
  | xi0.0025_f0.25 | 0.19602 | 0.20060 | 0.20142 |
  | xi0.0025_f0.5 | 0.19598 | 0.20065 | 0.20154 |
  | xi0.0025_f1 | 0.19603 | 0.20085 | 0.20187 |

- Decisión: **sin cambios**. Toda la mejora sobre la configuración actual es la
  de la fila 20; reajustar no añade nada, y el procedimiento elige para
  2026/27 los hiperparámetros que ya tenía. `xi` = 0.0025 es mejor en lo
  reciente y peor en 2002/03–2017/18: adoptarlo sería elegir mirando lo
  reciente, que D-01 no permite.
- Limitación: `peso_corto` y `xi_corto` se fijaron en lo elegido con todas las
  temporadas hasta 2025/26, así que en esta corrida esa parte no se eligió
  solo con el pasado de cada temporada. La estimación limpia es la de la
  fila 20, que sí los elige temporada a temporada.

## Cifras de desarrollo citadas en el README

Recalculadas el 2026-12-25 sobre `resultados/combinada.csv` (configuración
final, 8.318 partidos):

- Empates: predicho 24,2%, real 24,7% (diferencia +0.0050 [−0.0039, +0.0140]).
- Cuando modelo y mercado pre-partido discrepan 10 puntos o más (924 partidos),
  el mercado tiene mejor RPS en el 61% (60,6%); con 15 o más (188), en el 62%
  (62,2%).
