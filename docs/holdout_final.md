# Evaluación final en el hold-out

Generado el 2026-11-15 por `scripts/evaluacion_final.py`, una sola vez, con la configuración congelada en `docs/experimentos.md` (fila 13). Temporadas: 2023/2024, 2024/2025, 2025/2026. Ningún hiperparámetro, opción ni umbral se eligió mirando estas temporadas.

## Modelo final

```
Modelo final contra el modelo base
----------------------------------
Partidos evaluados: 1140  (2023-08-11 -> 2026-05-24)

1X2 sobre todos los partidos: RPS 0.2026 (IC95 0.1951-0.2103)  LogLoss 0.9869  Brier 0.5886  acierto 52.2%
                        azar: RPS 0.2370  LogLoss 1.0986  Brier 0.6667

Contra el mercado (cuotas pre-partido), 1140 partidos con cuota:
                  RPS   LogLoss    Brier   acierto      ECE
  modelo       0.2026    0.9869   0.5886     52.2%   0.0177
  mercado      0.1955    0.9654   0.5744     54.0%   0.0144
  modelo - mercado, RPS     : +0.0071  IC95 [+0.0042, +0.0100]
  modelo - mercado, LogLoss : +0.0215  IC95 [+0.0126, +0.0306]
  modelo - mercado, Brier   : +0.0142  IC95 [+0.0080, +0.0205]

Contra el mercado (cuotas de cierre), 1140 partidos con cuota:
                  RPS   LogLoss    Brier   acierto      ECE
  modelo       0.2026    0.9869   0.5886     52.2%   0.0177
  mercado      0.1940    0.9603   0.5704     54.7%   0.0084
  modelo - mercado, RPS     : +0.0086  IC95 [+0.0054, +0.0118]
  modelo - mercado, LogLoss : +0.0266  IC95 [+0.0166, +0.0367]
  modelo - mercado, Brier   : +0.0182  IC95 [+0.0113, +0.0251]

Calibracion 1X2 (las tres probabilidades juntas)   ECE 0.0177
    rango             n   predicho  observado      dif
    0%-10%          102      7.5%       4.9%    -2.5%
    10%-20%         508     16.2%      16.3%    +0.1%
    20%-30%        1335     24.4%      26.3%    +1.9%
    30%-40%         462     35.1%      33.1%    -2.0%
    40%-50%         397     44.9%      44.1%    -0.8%
    50%-60%         294     54.7%      50.3%    -4.4%
    60%-70%         190     64.5%      65.3%    +0.8%
    70%-80%         103     74.5%      71.8%    -2.6%
    80%-90%          24     83.7%      91.7%    +8.0%
    media predicha L/E/V  44.7% / 22.4% / 32.9%   real  43.2% / 24.5% / 32.4%

Calibracion +2.5 goles   ECE 0.0314   Brier 0.2422   predicho 56.0%  real 58.8%
    rango             n   predicho  observado      dif
    40%-50%         206     46.5%      50.5%    +4.0%
    50%-60%         616     55.2%      59.1%    +3.9%
    60%-70%         280     63.3%      63.2%    -0.0%
    70%-80%          26     74.2%      69.2%    -4.9%
    contra el mercado (1140 partidos): Brier modelo 0.2422, mercado 0.2392, ECE mercado 0.0290
    modelo - mercado, Brier: +0.0029  IC95 [-0.0005, +0.0063]

Calibracion ambos marcan   ECE 0.0425   Brier 0.2449   predicho 54.5%  real 58.3%
    rango             n   predicho  observado      dif
    40%-50%         215     47.2%      53.0%    +5.8%
    50%-60%         770     55.1%      59.5%    +4.3%
    60%-70%         154     61.8%      60.4%    -1.4%

Goles por partido: esperados 2.940, reales 2.988   (local 1.621 vs 1.613; visitante 1.319 vs 1.375)

Contra la corrida base (1140 partidos en comun):
  esta - base, RPS     : -0.0002  IC95 [-0.0008, +0.0005]
  esta - base, LogLoss : -0.0005  IC95 [-0.0027, +0.0017]
  esta - base, Brier   : -0.0001  IC95 [-0.0015, +0.0014]
  Veredicto por RPS: sin diferencia demostrable (el intervalo cruza el cero)
```

## Modelo base original

```
Modelo base
-----------
Partidos evaluados: 1140  (2023-08-11 -> 2026-05-24)

1X2 sobre todos los partidos: RPS 0.2027 (IC95 0.1956-0.2101)  LogLoss 0.9875  Brier 0.5887  acierto 52.2%
                        azar: RPS 0.2370  LogLoss 1.0986  Brier 0.6667

Contra el mercado (cuotas pre-partido), 1140 partidos con cuota:
                  RPS   LogLoss    Brier   acierto      ECE
  modelo       0.2027    0.9875   0.5887     52.2%   0.0132
  mercado      0.1955    0.9654   0.5744     54.0%   0.0144
  modelo - mercado, RPS     : +0.0072  IC95 [+0.0043, +0.0102]
  modelo - mercado, LogLoss : +0.0221  IC95 [+0.0130, +0.0314]
  modelo - mercado, Brier   : +0.0142  IC95 [+0.0080, +0.0208]

Contra el mercado (cuotas de cierre), 1140 partidos con cuota:
                  RPS   LogLoss    Brier   acierto      ECE
  modelo       0.2027    0.9875   0.5887     52.2%   0.0132
  mercado      0.1940    0.9603   0.5704     54.7%   0.0084
  modelo - mercado, RPS     : +0.0087  IC95 [+0.0056, +0.0120]
  modelo - mercado, LogLoss : +0.0272  IC95 [+0.0172, +0.0374]
  modelo - mercado, Brier   : +0.0183  IC95 [+0.0113, +0.0252]

Calibracion 1X2 (las tres probabilidades juntas)   ECE 0.0132
    rango             n   predicho  observado      dif
    0%-10%           77      7.7%       5.2%    -2.5%
    10%-20%         483     16.4%      15.3%    -1.1%
    20%-30%        1366     24.5%      25.9%    +1.4%
    30%-40%         497     35.1%      33.4%    -1.7%
    40%-50%         414     44.8%      43.7%    -1.1%
    50%-60%         297     54.7%      53.9%    -0.8%
    60%-70%         186     64.7%      65.6%    +0.9%
    70%-80%          81     74.8%      75.3%    +0.5%
    media predicha L/E/V  44.6% / 22.8% / 32.6%   real  43.2% / 24.5% / 32.4%

Calibracion +2.5 goles   ECE 0.0393   Brier 0.2430   predicho 55.7%  real 58.8%
    rango             n   predicho  observado      dif
    30%-40%          37     37.1%      56.8%   +19.6%
    40%-50%         236     45.9%      50.4%    +4.5%
    50%-60%         511     55.2%      59.5%    +4.3%
    60%-70%         317     63.8%      62.5%    -1.3%
    70%-80%          36     73.5%      72.2%    -1.3%
    contra el mercado (1140 partidos): Brier modelo 0.2430, mercado 0.2392, ECE mercado 0.0290
    modelo - mercado, Brier: +0.0038  IC95 [+0.0000, +0.0075]

Calibracion ambos marcan   ECE 0.0458   Brier 0.2453   predicho 54.9%  real 58.3%
    rango             n   predicho  observado      dif
    40%-50%         254     46.6%      55.5%    +8.9%
    50%-60%         631     55.2%      58.8%    +3.6%
    60%-70%         251     62.7%      60.2%    -2.5%

Goles por partido: esperados 2.935, reales 2.988   (local 1.619 vs 1.613; visitante 1.317 vs 1.375)
```

## Por temporada

| temporada | partidos | RPS base | RPS final | final − base | RPS mercado (pre) | final − mercado |
|---|---|---|---|---|---|---|
| 2023/2024 | 380 | 0.1896 | 0.1882 | -0.0014 | 0.1832 | +0.0051 |
| 2024/2025 | 380 | 0.2060 | 0.2056 | -0.0004 | 0.1975 | +0.0081 |
| 2025/2026 | 380 | 0.2126 | 0.2139 | +0.0013 | 0.2060 | +0.0080 |

## Control informativo: mezclar el modelo final con el mercado

Pasado = desarrollo; las temporadas del hold-out se corrigen con lo aprendido antes de ellas.

```
Partidos del detalle: 9458; corregidos/evaluados: 1140

1. Calibracion 1X2 por temperatura (p^b, b aprendido con temporadas previas)
  corregido - original, RPS               +0.00013  IC95 [-0.00014, +0.00039]  sin diferencia demostrable
  corregido - original, LogLoss           +0.00052  IC95 [-0.00046, +0.00149]  sin diferencia demostrable
  corregido - original, Brier             +0.00043  IC95 [-0.00022, +0.00107]  sin diferencia demostrable
  ECE 1X2: original 0.0177 -> corregido 0.0201

2. Calibracion de +2.5 goles
  platt: Brier corregido - original       -0.00045  IC95 [-0.00114, +0.00022]  sin diferencia demostrable
                                          ECE 0.0314 -> 0.0270
  isotonica: Brier corregido - original   +0.00038  IC95 [-0.00088, +0.00170]  sin diferencia demostrable
                                          ECE 0.0314 -> 0.0318

2. Calibracion de ambos marcan
  platt: Brier corregido - original       -0.00033  IC95 [-0.00072, +0.00005]  sin diferencia demostrable
                                          ECE 0.0425 -> 0.0444
  isotonica: Brier corregido - original   -0.00067  IC95 [-0.00175, +0.00038]  sin diferencia demostrable
                                          ECE 0.0425 -> 0.0383

3. Combinar modelo + mercado en 1X2 (cuota pre-partido)
  1140 partidos con cuota. RPS: mezcla 0.1959, mercado 0.1955
  mezcla - mercado, RPS                   +0.00038  IC95 [+0.00002, +0.00073]  EMPEORA
  RPS modelo solo 0.2026
  mezcla - modelo solo, RPS               -0.00668  IC95 [-0.00948, -0.00396]  MEJORA
  modelo solo - mercado, RPS              +0.00706  IC95 [+0.00417, +0.00996]  EMPEORA
  peso del modelo (w_modelo) por temporada: media 0.075, min 0.056, max 0.087
  peso del mercado (w_mercado):             media 0.936, min 0.921, max 0.955
  ultimas temporadas (w_modelo, w_mercado): 2023/2024 (0.09, 0.92); 2024/2025 (0.08, 0.93); 2025/2026 (0.06, 0.96)

3. Combinar modelo + mercado en 1X2 (cuota de cierre)
  1140 partidos con cuota. RPS: mezcla 0.1941, mercado 0.1940
  mezcla - mercado, RPS                   +0.00008  IC95 [-0.00004, +0.00020]  sin diferencia demostrable
  RPS modelo solo 0.2026
  mezcla - modelo solo, RPS               -0.00851  IC95 [-0.01172, -0.00532]  MEJORA
  modelo solo - mercado, RPS              +0.00859  IC95 [+0.00541, +0.01179]  EMPEORA
  peso del modelo (w_modelo) por temporada: media -0.002, min -0.031, max 0.019
  peso del mercado (w_mercado):             media 0.998, min 0.970, max 1.028
  ultimas temporadas (w_modelo, w_mercado): 2023/2024 (0.02, 0.97); 2024/2025 (0.01, 1.00); 2025/2026 (-0.03, 1.03)

4. Combinar modelo + mercado en mas de 2.5 goles (cuota pre-partido)
  1140 partidos con cuota. Brier: mezcla 0.2392, mercado 0.2392, modelo solo 0.2422
  mezcla - mercado, Brier                 -0.00003  IC95 [-0.00024, +0.00017]  sin diferencia demostrable
  mezcla - modelo solo, Brier             -0.00297  IC95 [-0.00628, +0.00041]  sin diferencia demostrable
  peso del modelo en logit: media -0.021; del mercado: 0.974
```
