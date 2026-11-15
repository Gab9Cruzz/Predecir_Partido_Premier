# Registro de experimentos

Cada cambio al modelo se prueba contra la línea base con el mismo protocolo y
deja una fila en esta tabla, se acepte o no.

## Protocolo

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

Cómo se reproduce una fila:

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
