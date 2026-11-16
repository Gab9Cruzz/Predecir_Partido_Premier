# Plan de mejoras (rama `mejoras-fable`)

Objetivo: bajar el RPS del modelo en el backtest walk-forward de Premier League
y, sobre todo, mejorar su calibración (favoritos y goles totales), y convertir
el seguimiento en vivo en algo automático y auditable. La meta realista es
acercarse al mercado (diferencia de RPS menor que +0.002), no superarlo.

Punto de partida, en desarrollo: RPS 0.1974; +0.0032 contra el mercado
pre-partido (IC 95% [+0.0022, +0.0042]). Resultado final en el hold-out:
RPS 0.2026, +0.0071 [+0.0042, +0.0100] contra el mercado; la meta (< +0.002) no se
alcanzó. Ver [holdout_final.md](holdout_final.md). El detalle y los resultados de cada
experimento están en [experimentos.md](experimentos.md); el origen de los datos,
en [datos.md](datos.md).

## Reglas

1. Cero fuga de datos: todo parámetro, feature o calibrador se calcula solo con
   información anterior al partido. Si algo "le gana al mercado", se asume fuga
   hasta demostrar lo contrario.
2. Protocolo fijo: desarrollo hasta 2022/23; hold-out 2023/24 a 2025/26, que se
   evalúa una sola vez en la Fase 5.
3. Una mejora por vez, cada una con su commit y su fila en `experimentos.md`.
   Si el intervalo de confianza de la diferencia de RPS cruza el cero, no es
   una mejora: se documenta y se revierte, sin dejar código muerto.
4. La CLI existente no se rompe: lo nuevo se agrega.
5. Dependencias: numpy, scipy, pandas y requests (más pytest para los tests).
   Cualquier otra se consulta antes.
6. Sin push ni merge sin consultar.
7. Al cerrar cada fase: reporte y espera de aprobación antes de seguir.

Fuera de alcance: scraping de alineaciones, lesiones o xG de terceros, y
cualquier lógica de apostar para ganar dinero (EV y Kelly quedan como
diagnóstico).

## Fases

### Fase 0 — Línea base y red de seguridad · hecha

- Ingesta reproducible de Premier + Championship (`BD_SQLITE/ingesta.py`):
  recupera 282 partidos que se perdían, deduce la temporada en curso, actualiza
  también Championship, maneja partidos aplazados y guarda las cuotas de cierre
  reales además de las pre-partido.
- Protocolo de evaluación (`futbol/evaluacion.py`) y opciones nuevas de
  `predecir.py backtest`: `--protocolo`, `--guardar`, `--comparar`.
- Tests con pytest (`tests/`), sin red y sin tocar la base real.
- `scripts/evaluar_seguimiento.py` y `datos/seguimiento_predicciones.csv` (el
  script se eliminó después: lo reemplaza `predecir.py evaluar`).
- Docstrings y mensajes desactualizados corregidos.
- Línea base fijada de nuevo con los datos corregidos.

### Fase 1 — Registro automático de predicciones · hecha

- Tabla `predicciones` en SQLite: fecha de la predicción, partido, versión del
  modelo (hash de commit + hiperparámetros), goles esperados, todas las
  probabilidades, y las cuotas del momento. Se guardan **siempre** las
  probabilidades del modelo y las del mercado, no una sola "fuente".
- Una predicción ya registrada no se sobrescribe; nunca se registra un partido
  ya jugado.
- `predecir.py proximos --registrar` y `predecir.py evaluar` (métricas en vivo
  por versión del modelo, contra el mercado). Reemplaza la hoja de cálculo.
- Script que importa las 68 predicciones de la hoja a esa tabla.

### Fase 2 — Mejoras del modelo (cada una contra la línea base) · hecha

Orden propuesto. El primer punto no estaba en el pedido original: se antepone
porque ataca lo único que el backtest sí muestra roto.

0. Regularización separada para la fuerza del equipo (ataque + defensa) y para
   su estilo (ataque − defensa).
1. Ventaja local variable en el tiempo; por equipo con regularización fuerte.
2. Nivel de goles (mu) dinámico.
3. Empate: ρ dependiente de las λ, inflación de la diagonal, Poisson bivariado.
4. Sobredispersión: Weibull o binomial negativa frente a Poisson.
5. Ratings con tiros y tiros a puerta (cobertura del 100% en todas las
   temporadas).
6. Retuneo de xi y de la regularización, y revalidación de la corrección de
   ascenso.

Expectativa honesta: de los puntos 3 y 4 se espera poco, porque en desarrollo
el empate ya está bien calibrado y la distribución de goles totales ajusta
bien. Se prueban igual y se documenta lo que salga.

### Fase 3 — Combinación con el mercado y calibración · hecha, nada adoptado

- Stacking walk-forward entre modelo y mercado (1x2). Si el peso óptimo del
  modelo es ~0, se reporta así. Un diagnóstico preliminar en muestra apunta a
  un peso cercano a 0,1 sin ganancia.
- Cuotas de más/menos 2.5 para calibrar o comparar los goles totales.
- Calibración post-hoc ajustada solo con el pasado. Un diagnóstico preliminar
  (un exponente aprendido temporada a temporada) da −0.0003 de RPS con
  intervalo que cruza el cero: se espera más de arreglar la estructura (Fase 2)
  que de recalibrar al final.

### Fase 4 — Salida más útil · hecha

- Top-3 de marcadores con probabilidad acumulada y distribución de goles
  totales.
- Intervalos de incertidumbre de las λ, visibles con `--detalle`.
- Avisos más claros cuando modelo y mercado discrepan mucho.

### Fase 5 — Cierre · hecha

- Evaluación final, una sola vez, en el hold-out, contra la línea base y el
  mercado, con intervalo de confianza.
- README (§5, §6, §7) con los resultados reales. Hasta entonces el §6 conserva
  la cifra vieja (0.1986 sobre 9.368 partidos), que ya no se reproduce.
- `experimentos.md` completo.

## Decisiones tomadas

| fecha | decisión |
|---|---|
| 15-nov-2026 | pytest va en `requirements.txt`, en una sección aparte de las dependencias de ejecución |
| 15-nov-2026 | Coventry–Hull (29-ago-2026) terminó 0-1: la base estaba bien y se corrigió la hoja |
| 15-nov-2026 | El mercado de referencia sigue siendo el 1x2 pre-partido; el cierre real se reporta como segunda columna |
| 15-nov-2026 | Se implementa todo el plan seguido, sin parar entre fases (el usuario lo pidió); siguen vigentes las reglas de arriba |
| 15-nov-2026 | Base recargada completa desde football-data.co.uk, con respaldo previo y el origen documentado en `datos.md` |

## Riesgos y dudas abiertas

- **Sobreajuste al conjunto de desarrollo**: una docena de experimentos sobre
  los mismos partidos. La defensa es el hold-out único de la Fase 5.
- **La referencia "mercado" cambia de casa con la época** (Bet365, luego
  Pinnacle, y Bet365 otra vez en 2026/27). No afecta la comparación entre
  versiones del modelo, sí la lectura de la distancia al mercado.
- **Pendiente menor**: 28 clubes sin código en `equipos_premier.py` (ver
  `datos.md`).

## Resultado del plan

* Fase 1: registro automático y `evaluar`, funcionando; las 68 predicciones de
  la hoja manual están importadas.
* Fase 2: 15 experimentos; aceptados con reservas la regularización separada y
  el Poisson bivariado (fila 13), rechazados el resto (ramas `rechazado/*`).
* Fase 3: calibración post-hoc y mezcla con el mercado, rechazadas.
* Fase 4: top-3 de marcadores, distribución de goles totales, intervalos de
  incertidumbre (`--detalle`) y avisos de discrepancia con el mercado.
* Fase 5: hold-out evaluado una vez. La mejora de desarrollo no se confirmó y
  la brecha con el mercado es mayor (+0.0071). README y `experimentos.md` al día.
