# Plan v2 — seguimiento en vivo, protocolo de origen móvil y experimentos del modelo

**Estado: terminado el 2026-12-25.** Resultado de cada tarea en
`docs/PROGRESS.md`; auditoría final en `docs/auditoria_v2.md`.

Rama `mejoras-fable`. Nivel 3 (varios módulos, cambio de verosimilitud, datos
reales de la base). Redactado el 2026-12-05 en la sesión de planificación; lo
ejecuta otra sesión **sin el contexto de esta**. Todo lo necesario está en este
archivo, en `CLAUDE.md`, en `docs/DECISIONS.md`, en `docs/PROGRESS.md` y en el
código.

`docs/plan.md` es el plan anterior (Fases 0–5, terminadas) y no se toca.

---

## 0. Reglas para quien ejecuta este plan

1. **Una tarea a la vez**, con el ciclo: releer la tarea → cambio mínimo →
   validar → revisar el diff completo como si fuera un PR ajeno → corregir →
   registrar en `docs/PROGRESS.md` (estado, comando ejecutado y su salida real
   resumida).
2. **La validación se ejecuta en la sesión y su salida se lee.** Si algo no
   puede ejecutarse, se escribe **"no ejecutada"** con el motivo. Nunca como
   superada. Nada de "debería funcionar": lo no ejecutado es "no verificado".
3. **Prohibido** debilitar, borrar o saltar pruebas; codificar valores para que
   una prueba pase; silenciar excepciones; desactivar los candados existentes
   (`--confirmar-holdout`, el candado de `scripts/evaluacion_final.py`).
4. Tras **tres intentos fallidos** sobre el mismo error: detenerse y consultar.
5. Mejoras fuera de alcance: se anotan en `docs/PROGRESS.md` como pendientes y
   **no** se implementan.
6. `docs/PROGRESS.md` debe permitir retomar sin contexto: estado actual,
   siguiente paso, bloqueos.
7. **Requieren autorización explícita del usuario en la sesión** (no basta con
   este plan): escribir en `BD_SQLITE/futbol_predicciones.db` (cualquier
   INSERT/UPDATE/DELETE/ALTER); cambiar la CLI pública o el formato de un CSV
   exportado más allá de lo que fija una tarea aprobada; borrar ramas,
   `git reset --hard`, `push`, `merge`; cualquier dependencia nueva.
8. Idioma: español en código, comentarios, commits y salida de consola, con el
   estilo actual (comentarios sin tildes en el código, como el resto del repo).
9. Al final de cada **fase**: detenerse y entregar el resumen de §11 del manual
   (ver §9 de este plan). No empezar la fase siguiente sin la conformidad del
   usuario.
10. Commits: uno por tarea (o por experimento en la Fase C), en la rama
    `mejoras-fable`, terminando con la línea de atribución que indique el
    entorno. Nunca `push`.

Comandos del proyecto (de `CLAUDE.md`):

| qué | comando |
|---|---|
| sintaxis | `python -m compileall -q predecir.py futbol BD_SQLITE scripts tests` |
| pruebas | `python -m pytest -q` |
| linter y tipos | no configurados → reportar "no ejecutada" |
| backtest (lento) | `python predecir.py backtest --protocolo dev --procesos 4` |

Estado inicial medido el 2026-12-05: `python -m pytest -q` → **130 passed in 32.78s**.

---

## 1. Análisis (Fase 1 del manual)

### 1.1 Qué se pide

1. Explicar con números por qué el RPS en vivo pasó de ~0.20 (68 partidos,
   método anterior) a ~0.24 (27 partidos, método nuevo): modelo, muestra o
   transcripción (H1).
2. Sustituir la hoja manual por el registro automático (`--registrar` +
   `evaluar`), con exportación al formato de la hoja.
3. Un protocolo de evaluación nuevo (origen móvil 2018/19–2025/26), porque el
   hold-out ya se consumió.
4. Probar, con ese protocolo, cambios que ataquen la subestimación de goles y
   empates en las temporadas recientes (H2, H3).

### 1.2 Dónde vive en el código (leído el 2026-12-05)

| archivo | qué hace hoy | qué toca este plan |
|---|---|---|
| `futbol/modelo/dixon_coles.py` | `DixonColes`: MLE con L-BFGS-B, `_objetivo_y_gradiente(theta, _Problema)` con gradiente analítico; `theta = [ataque(n), defensa(n), ventaja, rho, mu(n_ligas)]`; peso `exp(-xi·dias)`; covarianza bivariada en segunda etapa (`_ajustar_covarianza`, solo partidos con peso > 0.05); `hiperparametros()` alimenta la versión registrada; `CONFIG_BASE` reproduce el modelo base | T-C1, T-C2, T-C3, T-C4 |
| `futbol/backtest.py` | `ejecutar()` walk-forward (reajuste cada `refit_cada_dias`, `_ajustar_hasta(fecha)` usa partidos estrictamente anteriores), `evaluar_temporadas`, `opciones` → kwargs de `DixonColes`, `procesos` | T-C0 (selección por origen móvil) |
| `futbol/evaluacion.py` | métricas por partido, `ece`, `ic_bootstrap` (10.000, semilla 20261115), `resumir`, `comparar`, `informe`; reparto dev/hold-out fijo | T-B3, T-C0 |
| `futbol/registro.py` | tabla `predicciones` (UNIQUE `(partido_id, version_modelo)`, `INSERT OR IGNORE`), `version_modelo()` = commit (+`sucio`) + hiperparámetros, `detalle_por_version()` (si no hay cuotas guardadas usa la 1x2 pre-partido de la base y marca `cuotas_de_base`) | T-B1, T-B2, T-B3 |
| `scripts/importar_seguimiento.py` | importa la hoja con versión fija `hoja-manual`, empareja por temporada + local + visitante en E0 | T-A1 |
| `predecir.py` | CLI: `proximos [--registrar] [--jornada] [--resumen]`, atajo `--all`, `evaluar [--version]`, `backtest [--protocolo dev|holdout] [--opcion] [--comparar] [--guardar] [--procesos]` | T-B1, T-B2, T-B3 |

### 1.3 Estado real de los datos (consultado en solo lectura el 2026-12-05)

Estos hechos **corrigen** la descripción del prompt de planificación:

- La tabla `predicciones` **ya existe y tiene 98 filas**:
  - 68 con versión `hoja-manual` (origen `hoja_manual`): el bloque anterior de
    la hoja, ya importado (partidos del 29-ago al 08-nov). Coinciden fila a
    fila con `datos/seguimiento_predicciones.csv` actual (goles y probabilidad
    local; 0 diferencias).
  - 10 con versión `5a937c3|xi=0.0018|reg=0.5|reg_estilo=16.0|poisson_bivariado=True|ascenso=-0.043/-0.063`
    (registradas el 21-nov, partidos del 21 al 23-nov, todas con cuotas).
  - 20 con versión `5a937c3+sucio|…` (mismos hiperparámetros; registradas del
    27-nov al 05-dic; partidos del 27-nov al 06-dic). El `+sucio` venía de
    cambios sin commitear que **solo tocan la salida** (`--resumen`, detalle de
    `--all`; commit `b344238 Listo1`): es el mismo modelo.
  - Es decir: el bloque "Nuevo Metodo" de la hoja (30 partidos) **es una
    transcripción del registro automático**, que ya está en la base.
- Resultados cargados hasta el **2026-11-29** (falta correr
  `actualizar_resultados.py`): de los 30 partidos automáticos solo 10 tienen
  resultado en la base.
- Cuotas de 2026/27 (E0): `1x2` pre-partido en 130/130 partidos, `1x2_cierre`
  en 110, `over_under` 2.5 en 130.
- `datos/seguimiento_predicciones.csv` en el repo **es la hoja vieja** (68
  filas, sin la fila "Nuevo Metodo"). La hoja nueva no se copió todavía.
- No existen `CLAUDE.md`, `docs/Manual_de_ingenieria.pdf` ni
  `BD_SQLITE/futbol_predicciones.backup-2026-12-05.db`.

Métricas recalculadas desde la base (solo lectura, `registro.detalle_por_version`
+ `evaluacion.resumir`):

| | `hoja-manual` (68) | `5a937c3` (10, 21–23 nov) |
|---|---|---|
| RPS modelo (IC 95%) | 0.1996 [0.172, 0.229] | 0.2383 [0.164, 0.328] |
| RPS azar | 0.2263 | 0.2278 |
| RPS mercado pre-partido, mismos partidos | 0.2010 | 0.2447 |
| modelo − mercado (IC 95%) | −0.0014 [−0.0113, +0.0084] | −0.0064 [−0.0209, +0.0078] |
| acierto 1X2 | 48,5% | 40,0% |
| L/E/V predicho | 45,3 / 24,0 / 30,7% | 46,7 / 22,9 / 30,4% |
| L/E/V real | 39,7 / 30,9 / 29,4% | 60 / 30 / 10% |
| goles por partido esperado / real | 2.91 / 2.78 | 2.84 / 3.00 |
| +1.5 goles predicho / real | 78,8% / 72,1% | 77,3% / 90,0% |
| favoritos ≥ 55%: n / ganaron | 18 / 61,1% | 5 / 40,0% |

### 1.3 bis Hoja nueva revisada por el usuario (analizada el 2026-12-05, solo lectura)

El usuario entregó la hoja revisada en
`C:\Users\gabri\.claude\uploads\689095cf-8b8e-4290-94b0-2850402442e2\1e304204-seguimiento_predicciones - Predicciones (2).csv`
(T-00 la copia a `datos/seguimiento_predicciones.csv`). Estructura real:

- 496 líneas: cabecera de 29 columnas, 68 filas del bloque v1, **la fila
  separadora en la línea 70 con `Nuevo Metodo` en la 4.ª columna** (`xG Local`),
  no en la primera; 30 filas del bloque v2; ~390 filas vacías; y al final
  4 filas de leyenda (`Leyenda:`, `Columnas A-U: ...`, etc.) en la primera
  columna.
- **0 duplicados**: el usuario ya los quitó. La lógica de duplicados de T-A1 se
  mantiene (se probará con el CSV de ejemplo), pero en la hoja real debe dar 0.
- `Predicción 1X2`: `Local` 59, `Visitante` 29, `1` 6, `2` 4 (las 10 filas del
  5 y 6-dic). Sus `Acierto 1X2` dicen "No" aunque acierten: el importador no
  usa esa columna.
- Las 30 filas v2 tienen el marcador con espacios (`"2 - 0"`).
- Una celda vacía: `Prob. Ambos Marcan %` de Man City–Coventry (04-sep).
- 3 partidos del 06-dic sin resultado; los 7 del 05-dic tienen resultado en la
  hoja pero todavía no en la base.

Comparación con la base:

- **Resultados**: un solo partido distinto. **Coventry–Hull (28-ago): la hoja
  dice 1-0, la base dice 0-1.** Esto explica toda la diferencia entre las
  cifras del prompt y las de §1.3. Hay que saber cuál es el correcto antes de
  T-A2 (pregunta abierta al usuario; ver T-A2).
- **Transcripción del bloque v2 contra el registro automático `5a937c3…`**: los
  30 partidos están en las dos fuentes y **ninguna probabilidad difiere en más
  de 1 punto** (diferencia máxima 0,05 puntos, redondeo); los marcadores top
  coinciden quitando los espacios. Los errores de transcripción son solo de
  formato.

Métricas con los resultados de la hoja (reproducen las del prompt):

| | v1 (68) | v2 (27 jugados) | total (95) |
|---|---|---|---|
| RPS modelo (IC 95%) | 0.1941 [0.168, 0.222] | 0.2407 [0.189, 0.297] | 0.2073 [0.183, 0.233] |
| RPS azar | 0.2263 | 0.2222 | 0.2251 |
| **RPS mercado pre-partido, mismos partidos** | 0.1967 | **0.2437** | 0.2101 |
| modelo − mercado (IC 95%) | −0.0027 [−0.0127, +0.0070] | −0.0030 [−0.0191, +0.0117] | −0.0028 [−0.0115, +0.0056] |
| acierto 1X2 | 50,0% | 29,6% | 44,2% |
| L/E/V real | 41,2 / 30,9 / 27,9% | 40,7 / 33,3 / 25,9% | 41,1 / 31,6 / 27,4% |
| L/E/V predicho | 45,3 / 24,0 / 30,7% | 45,4 / 23,3 / 31,3% | 45,3 / 23,8 / 30,8% |
| goles real / esperado | 2.78 / 2.91 | 3.07 / 2.85 | 2.86 / 2.89 |
| +1.5 predicho / real | 78,8% / 72,1% | 77,5% / 88,9% | 78,4% / 76,8% |
| favoritos ≥ 55%: n / ganaron | 18 / 66,7% | 11 / 45,5% | 29 / 58,6% |

Empates en los 95: 31,6% real contra 23,8% predicho (z = 1,77).

**Lectura preliminar sobre H1 (T-A4 la confirma o la corrige):** en los 27
partidos del bloque nuevo el **mercado pre-partido rinde todavía peor que el
modelo (0.2437) y peor que el azar**, y el modelo queda en la misma posición
relativa frente al mercado en los dos bloques (−0.0027 y −0.0030). Eso apunta a
la muestra y no al modelo. La transcripción no explica nada (0 diferencias
numéricas). Falta el contrafactual base contra final (T-A3).

### 1.4 Qué más puede romperse

- **Registro auditable**: la clave `(partido_id, version_modelo)` + `INSERT OR
  IGNORE` es lo que impide reescribir predicciones. Cambiar `hiperparametros()`
  cambia la cadena de versión; renombrar versiones es un UPDATE sobre datos
  reales.
- **Contrato de la CLI**: `test_cli.py` y `test_jornada.py` fijan `--all`,
  `proximos`, `evaluar`. Cambiar el comportamiento por defecto de `--all` es un
  cambio de contrato (D-02).
- **Modelo por defecto**: `test_el_modelo_por_defecto_es_la_configuracion_final`
  y `test_el_modelo_base_conserva_el_comportamiento_original` fijan los valores
  por defecto. Toda opción nueva tiene que ser inactiva por defecto y
  reproducir exactamente el modelo actual.
- **Gradiente**: `test_gradiente_analitico_coincide_con_diferencias_finitas`
  protege `_objetivo_y_gradiente`; toda extensión necesita su propia prueba.
- **Backtest sin fuga**: `test_ningun_modelo_se_ajusta_con_partidos_de_la_fecha_evaluada_o_posteriores`,
  `test_cada_ajuste_recibe_solo_partidos_anteriores`,
  `test_cambiar_el_futuro_no_cambia_las_predicciones_del_pasado`.
- **Candados del hold-out**: `--protocolo holdout` exige `--confirmar-holdout`;
  `scripts/evaluacion_final.py` se niega a repetir. No se tocan (D-01 explica
  por qué el origen móvil no los necesita).
- **Rendimiento**: cada configuración en origen móvil es un walk-forward
  completo 2002–2026. Ver riesgo R6.

### 1.5 Cómo se comprobará

- Pruebas unitarias nuevas para cada tarea (CSV de ejemplo, gradiente contra
  diferencias finitas, selección sin fuga, exportación).
- `python -m pytest -q` verde al final de cada tarea.
- Para el modelo: protocolo de origen móvil (D-01) con IC bootstrap pareado.
- Para la base real: conteos antes/después de cada escritura autorizada y
  copia de seguridad verificada.

### 1.6 En dos frases

El empeoramiento en vivo se mide sobre 10–27 partidos con predicciones que ya
están en la base (versión `5a937c3`), así que primero se separa
muestra/modelo/transcripción con el contrafactual walk-forward (Fase A) y se
automatiza el seguimiento (Fase B). Los cambios de modelo (Fase C) tocan
`dixon_coles.py` y `backtest.py` y se verifican con el protocolo de origen
móvil 2018/19–2025/26 (D-01), con gradientes comprobados por diferencias finitas
y la suite completa verde.

---

## 2. Objetivo y alcance

**Objetivo.** (1) Dar un veredicto numérico sobre H1; (2) dejar el seguimiento
en vivo automático, versionado y exportable; (3) probar con un protocolo sin
fuga si H2/H3 tienen arreglo estructural; (4) dejar la configuración actual y,
si la hay, una candidata registrándose en paralelo en 2026/27.

**Dentro del alcance**: Fases A–D de este plan.

**Fuera del alcance**:
- Scraping de alineaciones, lesiones, xG de terceros o calendario de copas. Si
  la Fase C confirma que nada estructural cierra la brecha con el mercado, se
  reporta con números y se propone como fase opcional, sin implementarlo.
- Apuestas: EV y Kelly siguen siendo solo diagnóstico.
- Cambiar `docs/plan.md`, `docs/holdout_final.md` o los candados del hold-out.
- Repetir experimentos ya rechazados con el mismo diseño (3–7, 9, 10, 14–16 de
  `docs/experimentos.md`). T-C1 y T-C3 se diferencian explícitamente de 5 y 7.

**Dependencias nuevas**: ninguna (numpy, scipy, pandas, requests, pytest).

---

## 3. Componentes y archivos

| archivo | acción | tareas |
|---|---|---|
| `scripts/importar_seguimiento.py` | modificar | T-A1 |
| `tests/test_importar_seguimiento.py` | crear | T-A1 |
| `tests/datos/hoja_ejemplo.csv` | crear | T-A1 |
| `scripts/contrafactual_2026.py` | crear | T-A3 |
| `tests/test_contrafactual.py` | crear | T-A3 |
| `futbol/registro.py` | modificar | T-B1, T-B2, T-B3, T-D1 |
| `futbol/evaluacion.py` | modificar | T-B3, T-C0 |
| `predecir.py` | modificar | T-B1, T-B2, T-B3, T-D1 |
| `tests/test_registro.py`, `tests/test_cli.py`, `tests/test_evaluacion.py` | ampliar | T-B1–T-B3 |
| `futbol/backtest.py` | modificar | T-C0 |
| `scripts/origen_movil.py` | crear | T-C0 |
| `tests/test_origen_movil.py` | crear | T-C0 |
| `futbol/modelo/dixon_coles.py` | modificar | T-C1–T-C4 (solo lo aceptado queda) |
| `futbol/descanso.py` | crear (solo si T-C4 se acepta queda) | T-C4 |
| `futbol/fuentes/base.py` | modificar (campos opcionales de descanso) | T-C4 |
| `tests/test_dixon_coles.py` | ampliar | T-C1–T-C4 |
| `docs/experimentos.md` | ampliar (filas 17+) | T-A4, T-C* |
| `docs/DECISIONS.md`, `docs/PROGRESS.md` | mantener | todas |
| `README.md` §6–§7 | modificar | T-D2 |

No se elimina ningún archivo. Lo rechazado en la Fase C se archiva en ramas
locales `rechazado/expNN-...` (como hasta ahora) y se revierte en
`mejoras-fable`, sin código muerto.

---

## 4. Secuencia

```
Paso 0 (usuario) ─► T-00 ─► Fase A: T-A1 ─► T-A2* ─► T-A3 ─► T-A4 ─► [resumen + OK]
                           Fase B: T-B1 ─► T-B2 (D-02*) ─► T-B3 ─► [resumen + OK]
                           Fase C: T-C0 ─► T-C1 ─► T-C2 ─► (T-C3?) ─► T-C4 ─► (T-C5?) ─► [resumen + OK]
                           Fase D: T-D1 ─► T-D2 ─► T-D3 ─► [resumen final]
* = requiere autorización explícita en la sesión
```

La Fase B no depende de la C. La Fase C depende de T-A3 solo para la condición
de T-C3.

---

## 5. Tareas

### T-00: Precondiciones y commit de los documentos de planificación
- Objetivo: confirmar que el Paso 0 está hecho y versionar el plan aprobado.
- Alcance (incluye / excluye): incluye comprobar archivos y hacer un commit de
  `docs/PLAN_v2.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`. Excluye correr
  `actualizar_resultados.py` (lo hace el usuario) y crear `CLAUDE.md`.
- Archivos: los tres de `docs/`.
- Resultado esperado: un commit "Plan v2: plan, decisiones y progreso".
- Validación:
  - `ls docs/Manual_de_ingenieria.pdf CLAUDE.md BD_SQLITE/futbol_predicciones.backup-2026-12-05.db`
    lista los tres.
  - La copia es íntegra: `python -c "import sqlite3;c=sqlite3.connect('file:BD_SQLITE/futbol_predicciones.backup-2026-12-05.db?mode=ro',uri=True);print(c.execute('pragma integrity_check').fetchone(), c.execute('select count(*) from predicciones').fetchone())"`
    imprime `('ok',)` y el mismo conteo que la base real.
  - La hoja nueva está en `datos/seguimiento_predicciones.csv`. Si no lo
    está, se copia desde la ruta de §1.3 bis (el usuario ya la entregó; es la
    "copia" del Paso 0.2) y `grep -c "Nuevo Metodo" datos/seguimiento_predicciones.csv`
    da 1.
  - `python -m pytest -q` → 130 passed.
- Criterio de terminado: las cuatro comprobaciones dan lo esperado y el commit
  existe (`git log -1 --stat` muestra solo los tres archivos de `docs/`). Si
  falta alguna precondición: **detenerse y avisar** (no se sigue).
- Estado: validado

### Fase A — Diagnóstico de los partidos en vivo (sin cambiar el modelo)

### T-A1: Importador de la hoja con dos bloques, duplicados y formatos mixtos
- Objetivo: que `scripts/importar_seguimiento.py` lea la hoja nueva sin
  errores de transcripción que contaminen la evaluación.
- Alcance (incluye / excluye):
  - Incluye: separar la lógica pura de lectura en una función
    `leer_hoja(ruta) -> tuple[list[dict], dict]` (filas normalizadas + avisos)
    que no toca la base; `importar(ruta, conn)` la usa.
  - Fila separadora: una fila con `Local` y `Visitante` vacíos en la que
    **alguna** celda, sin tildes, en minúsculas y sin espacios sobrantes, es
    `nuevo metodo` (en la hoja real está en la 4.ª columna, `xG Local`). Hay
    que detectarla **antes** del filtro actual de filas vacías, que hoy la
    descarta en silencio. Todo lo anterior recibe la versión
    `hoja-manual-v1`; lo posterior, `hoja-manual-v2`. Sin separador, todo es
    `v1`. Constantes `VERSION_V1`, `VERSION_V2` en el módulo.
  - Filas que no son partidos (vacías, o con texto solo en la primera columna,
    como las 4 de la leyenda del final: `Leyenda:`, `Columnas A-U: ...`) se
    ignoran sin aviso, como hoy.
  - Celdas de probabilidad vacías (hay una: `Prob. Ambos Marcan %` de Man
    City–Coventry) → `None`, como hoy.
  - Resultado de la hoja contra la base: si la hoja trae goles y la base
    también, y no coinciden, aviso con el partido y los dos marcadores
    (`"resultado_distinto"`). La base manda en la evaluación; el importador
    no modifica la tabla `partidos`.
  - Selección de bloques: `importar(ruta, conn, bloques=("v1", "v2"))` y en la
    línea de comandos del script `--bloques v1,v2` (por defecto los dos). Es
    un script, no la CLI pública.
  - Duplicados exactos (todas las celdas iguales tras quitar espacios de los
    extremos): se conserva la primera aparición; aviso
    `"[!] N filas duplicadas ignoradas"`. Dos filas del mismo partido que
    **no** son idénticas: no se importa ninguna de las dos y se avisa con el
    partido (no se elige a ciegas).
  - "Predicción 1X2": acepta `Local`, `Empate`, `Visitante`, `1`, `X`, `2`
    (mayúsculas/minúsculas indiferentes) y normaliza a
    `Local/Empate/Visitante`. Otro valor → aviso y la fila se omite. La columna
    no se guarda en la base (se deduce de las probabilidades), pero se valida
    contra el argmax de las probabilidades: si no coincide, aviso (es un error
    de transcripción).
  - Marcadores ("Marcador top (predicho)" y "Marcador real"): `"2 - 0"`,
    `"2-0"`, `" 2 -0 "` → `"2-0"` (regex `^\s*(\d+)\s*-\s*(\d+)\s*$`); otro
    formato → aviso y la fila se omite.
  - Filas sin resultado (goles reales vacíos): se importan igual (la
    predicción es válida; `evaluar` solo usa partidos con resultado de la
    base).
  - Lo que hoy hace `importar` (empareje por temporada + local + visitante,
    `INSERT OR IGNORE`, aviso de registro posterior al partido) se conserva.
  - Excluye: escribir en la base real (eso es T-A2); cambiar el esquema.
- Archivos: `scripts/importar_seguimiento.py`, `tests/test_importar_seguimiento.py`
  (nuevo), `tests/datos/hoja_ejemplo.csv` (nuevo; ~10 filas inventadas con las
  29 columnas reales de la hoja, que incluya: bloque v1, fila "Nuevo Metodo"
  **en la 4.ª columna**, un duplicado exacto, un duplicado no exacto, una fila
  `1`/`2`, un marcador `"2 - 0"`, una fila sin resultado, una probabilidad
  vacía, filas vacías y una fila de leyenda al final). La prueba existente
  `test_la_hoja_manual_se_importa_una_sola_vez` (en `tests/test_registro.py`)
  se adapta **solo** en el nombre de la versión esperada si cambia; no se
  debilita.
- Resultado esperado: `leer_hoja` devuelve las filas normalizadas con su
  versión y un diccionario de avisos `{"duplicados": n, "conflictos": [...],
  "formato": [...], "1x2_incoherente": [...]}`.
- Validación: `python -m pytest -q tests/test_importar_seguimiento.py tests/test_registro.py`
  y la suite completa.
- Criterio de terminado: existen y pasan, como mínimo,
  `test_separador_asigna_v1_y_v2`, `test_duplicados_exactos_se_ignoran_con_aviso`,
  `test_duplicado_no_exacto_no_se_importa`, `test_acepta_1x2_numerico_y_textual`,
  `test_normaliza_marcador_con_espacios`, `test_fila_sin_resultado_se_importa`,
  `test_importar_no_duplica_al_repetir`, `test_leyenda_y_filas_vacias_se_ignoran`,
  `test_resultado_distinto_de_la_base_avisa`, `test_bloques_filtra_lo_importado`
  (con base SQLite en memoria); `python -m pytest -q` sale con código 0; y
  `leer_hoja` sobre la hoja real (solo lectura) da exactamente: 68 filas v1,
  30 v2, separador detectado, 0 duplicados, 0 conflictos, 0 errores de formato,
  0 `1x2_incoherente`.
- Estado: validado

### T-A2: Importación a la base real y evaluación por versión  ⚠ requiere autorización
- Objetivo: tener en la base las dos versiones de la hoja y medir cada una
  contra el mercado pre-partido en los mismos partidos.
- Alcance (incluye / excluye):
  - Antes de escribir: pedir autorización explícita **en la sesión**,
    confirmar que existe la copia del Paso 0 (comando de T-00) y que el
    usuario corrió `actualizar_resultados.py` (la base debe tener resultados
    posteriores al 2026-11-29).
  - **Antes de nada, preguntar al usuario por Coventry–Hull (28-ago): la hoja
    dice 1-0 y la base 0-1.** Si la base está mal, corregirla es otra escritura
    autorizada (un `UPDATE` de `partidos` con el id del partido) y hay que
    comprobar después que `actualizar_resultados.py` no la vuelva a pisar. Si
    la hoja está mal, solo se anota. Hasta tener la respuesta, toda cifra de
    v1 se da con los resultados de la base y se advierte.
  - La forma exacta depende de la decisión D-03 (ver `docs/DECISIONS.md`). Con
    la opción recomendada: (1) `UPDATE predicciones SET version_modelo =
    'hoja-manual-v1' WHERE version_modelo = 'hoja-manual'` (68 filas), en una
    transacción, y (2) `python scripts/importar_seguimiento.py --bloques v1`:
    el bloque v1 queda como "ya estaban" (0 filas nuevas) y v2 **no** se importa
    porque es idéntico al registro automático (ver §1.3 bis). Con la
    alternativa de importar v2: `--bloques v1,v2`.
  - Auditoría de transcripción: para cada partido con fila `hoja-manual-v2` y
    fila automática `5a937c3…`, listar diferencias de más de 1 punto en
    cualquier probabilidad (1X2, +1.5, +2.5, +3.5, ambos marcan, local −1.5) o
    marcador top distinto. Se hace con una consulta de solo lectura (puede ir
    como función `auditar_transcripcion(conn)` en el script, con prueba).
  - Después: `python predecir.py evaluar` y reportar, por versión, RPS del
    modelo, RPS del mercado pre-partido en los mismos partidos y la diferencia
    con IC (ya lo imprime `evaluacion.informe`).
  - Recalcular la tabla de §1.3 con la hoja nueva y explicar cualquier
    diferencia con las cifras del prompt (por ejemplo, un resultado distinto en
    la hoja).
  - Excluye: borrar filas; tocar las filas automáticas.
- Archivos: ninguno de código (salvo la función de auditoría, si se agrega a
  `scripts/importar_seguimiento.py` con su prueba). Resultados en
  `docs/PROGRESS.md`.
- Resultado esperado: conteos `SELECT version_modelo, COUNT(*) FROM predicciones GROUP BY 1`
  antes y después, coherentes con lo esperado (v1: 68; v2: 0 con la opción
  recomendada de D-03 o 30 con la alternativa; automáticas sin cambios:
  10 + 20). La auditoría de transcripción debe dar 0 diferencias de más de
  1 punto, como en el análisis previo; si da otra cosa, se explica.
- Validación: los conteos antes/después; `python -m pytest -q`; salida de
  `python predecir.py evaluar` pegada en el resumen.
- Criterio de terminado: hay autorización registrada en `docs/PROGRESS.md`
  (fecha y texto); las filas automáticas siguen siendo 30 con los mismos
  `id`; el total de filas nuevas es el esperado; `evaluar` muestra un bloque por
  versión con su comparación contra el mercado.
- Estado: validado

### T-A3: Contrafactual walk-forward de 2026/27
- Objetivo: separar el efecto del cambio de modelo del de la muestra.
- Alcance (incluye / excluye):
  - Script `scripts/contrafactual_2026.py`, **solo lectura** de la base.
    Para cada partido de E0 2026/27 con resultado, ajustar dos modelos —
    `DixonColes(**CONFIG_BASE)` y `DixonColes()` (configuración final) — con
    los partidos jugados **estrictamente anteriores** al corte, y predecir con
    la corrección de ascenso (`CORRECCION_ASCENSO`, `mapa_ascendidos`), como
    `predecir.py`.
  - Corte de datos: si el partido tiene una predicción registrada (cualquier
    versión), `corte = min(fecha_prediccion[:10] + 1 día, fecha del partido)`
    (es decir, datos jugados hasta el día de la predicción inclusive, como en
    vivo); si no, `corte = fecha del partido`. `referencia` del ajuste =
    `ultima_fecha_datos` (como en vivo, no como el backtest). Agrupar partidos
    con el mismo corte para no reajustar de más.
  - Reporta, para tres conjuntos: los 27 del bloque nuevo jugados, los 95 de la
    hoja jugados (68 + 27) y todos los de 2026/27 jugados:
    - RPS base, RPS final, RPS mercado pre-partido y de cierre (mismos
      partidos), con IC de cada diferencia (pareado, `ic_bootstrap`).
    - Diferencia media absoluta de probabilidades 1X2 entre base y final.
    - Los 7 partidos con peor RPS del modelo final en el bloque nuevo, y el RPS
      del mercado en esos 7.
    - Empates y goles: L/E/V predicho y real, goles esperados y reales.
  - Coincidencia con lo registrado: para cada partido con fila
    `5a937c3…`, diferencia máxima entre la probabilidad regenerada por la
    configuración final y la registrada; para cada fila `hoja-manual-v1`,
    contra la del modelo base. Lista de las que difieren en más de 1 punto,
    con la causa probable (el bloque v1 lo produjo el código de `main` previo a
    esta rama, con la ingesta anterior: ver suposición S4).
  - Guarda el detalle en `resultados/contrafactual_2026.csv` (ignorado por git).
  - Excluye: cambiar el modelo; usar resultados del propio día del partido.
- Archivos: `scripts/contrafactual_2026.py`, `tests/test_contrafactual.py`.
- Resultado esperado: tablas impresas y pegadas en `docs/PROGRESS.md`.
- Validación: `tests/test_contrafactual.py::test_el_corte_excluye_el_dia_del_partido_y_posteriores`
  (con partidos sintéticos: el modelo de cada partido tiene
  `ultima_fecha_datos < fecha del partido` y `≤ fecha de predicción`);
  `test_misma_entrada_misma_salida` (determinismo); suite completa; ejecución
  real del script.
- Criterio de terminado: las dos pruebas pasan; el script corre sin error sobre
  la base real y produce las tres tablas; en la configuración final, la
  diferencia máxima con las 30 filas `5a937c3…` es ≤ 1 punto o cada excepción
  está listada y explicada.
- Estado: validado

### T-A4: Veredicto sobre H1
- Objetivo: decir, con números, si el empeoramiento viene del modelo, de la
  muestra o de la transcripción.
- Alcance (incluye / excluye): una sección nueva en `docs/experimentos.md`
  ("Seguimiento en vivo 2026/27: veredicto sobre H1") y su fila en la tabla
  (#17 si no hay otra antes). Reglas de lectura fijadas de antemano:
  - **Modelo**: la diferencia final − base en los 27 tiene IC entero por
    encima de cero, o la diferencia media absoluta de probabilidades es > 3
    puntos.
  - **Muestra**: la diferencia final − base cruza el cero **y** el mercado
    empeora en los 27 frente a los 68 en una magnitud comparable.
  - **Transcripción**: la auditoría de T-A2 encuentra diferencias que, al
    corregirlas, cambian el RPS de la hoja en más de 0.005.
  - Pueden ser varias a la vez; se reporta la magnitud de cada una.
  - Excluye: decidir cambios de modelo a partir de estos partidos (D-01 lo
    prohíbe).
- Archivos: `docs/experimentos.md`.
- Resultado esperado: un párrafo con la tabla de T-A3 y la conclusión.
- Validación: revisión del texto contra las salidas de T-A2/T-A3 (cada cifra
  del texto aparece en una salida pegada en `docs/PROGRESS.md`).
- Criterio de terminado: la sección existe, cada número tiene su fuente y la
  conclusión aplica literalmente las reglas de arriba.
- Estado: validado

**Fin de la Fase A → resumen de §11 y esperar conformidad.**

### Fase B — Seguimiento automático

### T-B1: `evaluar --csv <ruta> --desde AAAA-MM-DD`
- Objetivo: generar la hoja desde la base, sin transcribir a mano.
- Alcance (incluye / excluye):
  - Flags nuevos y opcionales de `evaluar` (sin ellos, el comando hace lo
    mismo que hoy): `--csv RUTA` escribe el CSV; `--desde FECHA` filtra por
    fecha del partido (≥). Se combinan con `--version`.
  - El CSV incluye **también** partidos sin resultado (columnas de resultado
    vacías), para que sirva antes de la jornada.
  - Columnas, en este orden: las 29 de la hoja actual con sus nombres exactos
    (ver la cabecera de `datos/seguimiento_predicciones.csv`) y al final
    `Fecha partido`, `Cuota Local`, `Cuota Empate`, `Cuota Visitante`,
    `Prob. mercado Local %`, `Prob. mercado Empate %`, `Prob. mercado Visitante %`,
    `Cuotas de la base` (`Sí` si no se guardaron al predecir), `Versión`.
  - Formatos: porcentajes con un decimal y punto decimal (como la hoja);
    `Predicción 1X2` y `Resultado real 1X2` como `Local/Empate/Visitante`;
    marcadores `"2-0"`; aciertos `Sí/No` (vacíos si no hay resultado);
    `Cuota justa` = 1/p con dos decimales; dobles oportunidades = sumas.
  - `Prob. marcador top %`: la base no la guarda. Según D-04: con la opción
    recomendada, columna nueva nullable `p_marcador_top` (migración con
    autorización) que `registrar` rellena desde ahora; vacía en filas viejas.
    Sin autorización: columna vacía.
  - Lógica en `futbol/registro.py` (`filas_hoja(conn, desde, version)` y
    `guardar_hoja(filas, ruta)`), sin lógica de presentación en `predecir.py`.
  - Excluye: cambiar el formato de las columnas existentes.
- Archivos: `futbol/registro.py`, `predecir.py`, `tests/test_registro.py`,
  `tests/test_cli.py`.
- Resultado esperado: `python predecir.py evaluar --csv resultados/hoja.csv --desde 2026-11-21`
  escribe un CSV con 38 columnas y una fila por predicción registrada desde
  esa fecha.
- Validación: pruebas `test_la_hoja_exportada_tiene_las_columnas_de_la_manual`,
  `test_desde_filtra_por_fecha_del_partido`,
  `test_partido_sin_resultado_sale_con_resultado_vacio`,
  `test_el_formato_es_el_de_la_hoja` (porcentaje, marcador, 1X2, Sí/No),
  `test_ida_y_vuelta_con_el_importador` (lo exportado lo lee `leer_hoja` sin
  avisos); suite completa; ejecución real contra la base (solo lectura).
- Criterio de terminado: las cinco pruebas pasan, la suite pasa y la ejecución
  real produce un CSV que `leer_hoja` lee con 0 avisos.
- Estado: validado

### T-B2: Aviso en `--all` de partidos sin registrar (y D-02)
- Objetivo: que no se pueda olvidar registrar una jornada.
- Alcance (incluye / excluye):
  - Siempre (no cambia el contrato): al final de `proximos --jornada` sin
    `--registrar`, si algún partido de la jornada no tiene predicción con la
    versión actual, imprimir
    `"AVISO: N de M partidos de esta fecha no estan registrados con la version actual. Usa --registrar."`.
    Consulta de solo lectura.
  - Solo si D-02 se aprueba: lo que diga D-02 (propuesta: registrar por
    defecto en `--all` salvo `--no-registrar` y salvo árbol sucio).
  - Excluye: cambiar `proximos` sin `--jornada`.
- Archivos: `futbol/registro.py` (`sin_registrar(conn, partidos, version)`),
  `predecir.py`, `tests/test_jornada.py` o `tests/test_cli.py`.
- Resultado esperado: el aviso aparece si y solo si faltan registros.
- Validación: `test_aviso_si_faltan_registros`, `test_sin_aviso_si_todo_registrado`
  (y, si D-02 se aprueba, `test_all_registra_por_defecto`,
  `test_no_registrar_lo_desactiva`, `test_arbol_sucio_no_registra_por_defecto`);
  suite completa.
- Criterio de terminado: las pruebas pasan y la decisión D-02 está en estado
  "aprobada" o "rechazada" en `docs/DECISIONS.md`.
- Estado: validado

### T-B3: `evaluar` por bloque de fechas, por versión y por configuración; calibración de empates y goles
- Objetivo: leer el seguimiento como lo leería el protocolo.
- Alcance (incluye / excluye):
  - Agrupación adicional **por configuración**: la versión sin el commit ni el
    `+sucio` (todo lo que sigue al primer `|`). Así `5a937c3|…` y
    `5a937c3+sucio|…` se leen juntas. Se imprime después de las secciones por
    versión.
  - Por bloque de fechas: por mes del partido dentro de cada configuración
    (tabla compacta: n, RPS modelo, RPS mercado, diferencia con IC).
  - Calibración nueva en `evaluacion.resumir`/`informe`: empate (predicho medio,
    real, diferencia con IC bootstrap de `real − predicho` y z aproximada);
    goles totales: media esperada y real con IC de la diferencia, y +1.5 / +2.5
    / +3.5 predicho contra real.
  - Excluye: cambiar las métricas existentes o su formato.
- Archivos: `futbol/evaluacion.py`, `futbol/registro.py`, `predecir.py`,
  `tests/test_evaluacion.py`, `tests/test_registro.py`.
- Resultado esperado: `python predecir.py evaluar` muestra las secciones nuevas.
- Validación: `test_configuracion_ignora_commit_y_sucio`,
  `test_calibracion_de_empates_con_ic`, `test_calibracion_de_goles_totales`,
  `test_bloques_por_mes`; las pruebas existentes de `informe` siguen pasando
  sin cambios; suite completa; ejecución real.
- Criterio de terminado: pruebas nuevas y existentes pasan; la salida real
  incluye las tres secciones.
- Estado: validado

**Fin de la Fase B → resumen de §11 y esperar conformidad.**

### Fase C — Experimentos del modelo (protocolo D-01)

Reglas comunes a T-C1…T-C5:
- Toda opción nueva de `DixonColes` es **inactiva por defecto** y con ella
  inactiva el modelo es idéntico al actual (prueba explícita, tolerancia 1e-12
  en probabilidades).
- `hiperparametros()` lista una opción nueva **solo si está activa**, para no
  cambiar la configuración registrada del modelo actual.
- Cada experimento: barrido de cribado con `--refit 28` (más barato) y
  confirmación del procedimiento completo con `--refit 7`; ambas cifras en
  `docs/experimentos.md`.
- Cada experimento reporta: RPS por temporada 2018/19–2025/26 (candidato,
  actual y mercado), agregado con IC pareado, ECE de 1X2, +2.5 y ambos marcan,
  diferencia contra el mercado pre-partido y de cierre, hiperparámetros elegidos
  en cada temporada, y la decisión con su porqué.
- Aceptado: commit con el código + fila. Rechazado: el código se commitea en
  una rama local `rechazado/expNN-<nombre>` creada desde `mejoras-fable`, se
  vuelve a `mejoras-fable`, se revierte el código y se commitea solo la fila y
  la sección de `docs/experimentos.md`.
- Si una mejora aparece solo en 2023/24–2025/26 y empeora 2018/19–2022/23: se
  reporta así y **no** se adopta sin conformidad del usuario (D-01).

### T-C0: Protocolo de origen móvil y nueva línea base
- Objetivo: implementar D-01 y medir la configuración actual con él.
- Alcance (incluye / excluye):
  - En `futbol/backtest.py`, función pura
    `seleccion_origen_movil(detalles: dict[str, list[dict]], temporadas_objetivo: list[str], primera_temporada_seleccion: str = "2002/2003") -> tuple[list[dict], dict[str, str]]`:
    para cada temporada S de `temporadas_objetivo`, elige el candidato con
    menor RPS medio sobre las filas con `primera_temporada_seleccion ≤
    temporada < S` (ventana creciente; empate → el primero en el orden del
    diccionario, que debe ser la configuración actual), y devuelve las filas de
    S de ese candidato (detalle "cosido") y el mapa S → candidato elegido.
    Antes de elegir, **filtra** las filas: un `assert` (no silenciable) de que
    ninguna fila usada para elegir S tiene `temporada ≥ S`.
  - `evaluacion.temporadas_del_protocolo("origen-movil", disponibles)` devuelve
    2002/03 … 2025/26 (todas las puntuables para elegir) y una constante
    `TEMPORADAS_ORIGEN_MOVIL = ("2018/2019", …, "2025/2026")`. **2026/27 nunca
    se puntúa** en ningún protocolo de backtest (prueba explícita).
  - `scripts/origen_movil.py` (no cambia la CLI pública):
    `python scripts/origen_movil.py --experimento NOMBRE --candidato actual: --candidato "a:xi_nivel=0.008,regularizacion_nivel=10" ... --refit 28 --procesos 4`.
    Para cada candidato corre `ejecutar(...)` con `evaluar_ligas={"E0"}`,
    `correccion_ascenso=CORRECCION_ASCENSO`, `evaluar_temporadas` = todas las
    puntuables hasta 2025/26, y guarda el detalle en
    `resultados/origen_movil/<hash de la config y refit>.csv` (caché: si existe,
    no se recalcula). Luego aplica `seleccion_origen_movil` e imprime: tabla por
    temporada (RPS procedimiento, actual, mercado; candidato elegido), agregado
    2018/19–2025/26 con IC de `procedimiento − actual` y de
    `procedimiento − mercado`, ECE 1X2 / +2.5 / ambos marcan, y el veredicto
    (`evaluacion._veredicto`). También imprime los dos subtotales 2018/19–2022/23
    y 2023/24–2025/26.
  - La configuración que se adoptaría en producción si se acepta es la que el
    procedimiento elige para 2026/27 (con todas las temporadas ≤ 2025/26).
  - Línea base: correr solo `--candidato actual:` (la configuración por
    defecto) y registrar su RPS por temporada como fila #18 (o la siguiente
    libre). Medir y anotar el tiempo de pared con `--refit 7` y `--refit 28`.
  - Excluye: tocar `cmd_backtest` y sus candados.
- Archivos: `futbol/backtest.py`, `futbol/evaluacion.py`,
  `scripts/origen_movil.py`, `tests/test_origen_movil.py`, `docs/experimentos.md`.
- Resultado esperado: la tabla de la línea base por temporada.
- Validación:
  - `tests/test_origen_movil.py::test_ninguna_temporada_se_elige_con_datos_propios_o_posteriores`:
    detalles sintéticos donde el candidato B es mucho mejor **solo** en S y
    después; la selección para S debe ser A, y para S+1 puede ser B.
  - `test_cambiar_el_futuro_no_cambia_la_eleccion_del_pasado`: alterar las
    filas de temporadas ≥ S no cambia el candidato elegido para S.
  - `test_con_un_solo_candidato_el_cosido_es_ese_candidato`.
  - `test_la_temporada_en_curso_nunca_se_puntua`.
  - Suite completa; ejecución real de la línea base.
- Criterio de terminado: las cuatro pruebas pasan; la suite pasa; la fila de
  línea base existe con RPS por temporada y tiempos medidos.
- Estado: validado (fila 18)

### T-C1: Dos escalas de tiempo (H3) — fuerzas con `xi`, nivel y ventaja con `xi_nivel`
- Objetivo: que `mu` y la ventaja local sigan los cambios recientes sin hacer
  más ruidosas las fuerzas de los equipos.
- Diferencia con experimentos previos: el 5 usaba un `mu` por temporada unido
  por un camino aleatorio (bloques por temporada) y el 3 una ventaja por
  temporada; aquí el decaimiento es continuo en días y no hay parámetros por
  temporada. Advertencia honesta: 3 y 5 sugieren que adaptar más rápido el
  nivel agrega ruido; la expectativa previa es baja.
- Alcance (incluye / excluye): parámetros nuevos de `DixonColes`:
  `xi_nivel: float | None = None` (None = desactivado) y
  `regularizacion_nivel: float = 10.0`. Ajuste en **dos etapas**: etapa 1 =
  el ajuste actual completo (con `xi`); etapa 2 = reestimar solo
  `(mu_1..mu_L, ventaja)` con ataque, defensa y rho fijos de la etapa 1 y pesos
  `exp(-xi_nivel·dias)`; luego `_ajustar_covarianza` con los valores finales.
  `incertidumbre()` sigue usando la covarianza de la etapa 1 (limitación
  documentada en el docstring).
- **Verosimilitud exacta (etapa 2)**. Con `â, d̂, ρ̂, m̂, v̂` de la etapa 1,
  para cada partido i (liga k, local h, visitante a, goles x, y, `d_i` días de
  antigüedad, `w_i = exp(-xi_nivel·d_i)`):
  - `log λh_i = m_k + v + â_h − d̂_a`, `log λa_i = m_k + â_a − d̂_h`
  - `ℓ_i = log τ(x, y; λh, λa, ρ̂) − λh + x·log λh − λa + y·log λa`
  - minimizar `F(m, v) = −Σ_i w_i·ℓ_i + ½·r·[Σ_k (m_k − m̂_k)² + (v − v̂)²]`,
    con `r = regularizacion_nivel` (el ridge ancla a la etapa 1 para que, con
    pocos partidos recientes, no se dispare).
- **Gradiente analítico**. Con `g_h = (x − λh) + λh·(∂τ/∂λh)/τ` y
  `g_a = (y − λa) + λa·(∂τ/∂λa)/τ` (las mismas derivadas de τ que ya calcula
  `_objetivo_y_gradiente`):
  - `∂F/∂v = −Σ_i w_i·g_h,i + r·(v − v̂)`
  - `∂F/∂m_k = −Σ_{i∈k} w_i·(g_h,i + g_a,i) + r·(m_k − m̂_k)`
  Implementar en una función suelta `_objetivo_y_gradiente_nivel(theta2, problema, etapa1)`
  (no clausura), para poder probarla con diferencias finitas.
- **Límites**: `m_k ∈ [−1.5, 2.0]`, `v ∈ [−1.0, 1.5]` (los mismos que hoy);
  `xi_nivel > xi` (si no, `ValueError`); `r ≥ 0`.
- Rejilla: `xi_nivel ∈ {0.004, 0.008, 0.016}` (semividas ≈ 173, 87, 43 días) ×
  `regularizacion_nivel ∈ {1, 10, 100}`, más el candidato `actual`.
- Archivos: `futbol/modelo/dixon_coles.py`, `tests/test_dixon_coles.py`,
  `docs/experimentos.md`.
- Resultado esperado: fila del experimento con todo lo de "Reglas comunes".
- Validación: `test_gradiente_nivel_coincide_con_diferencias_finitas`
  (diferencia relativa < 1e-5, con ρ ≠ 0 y dos ligas);
  `test_sin_xi_nivel_el_modelo_no_cambia` (probabilidades idénticas, tol 1e-12);
  `test_con_regularizacion_nivel_enorme_es_la_etapa_1` (r = 1e9 → diferencia
  < 1e-6); `test_xi_nivel_menor_que_xi_falla`; suite completa; corrida de
  `scripts/origen_movil.py`.
- Criterio de terminado: las cuatro pruebas pasan; la suite pasa; la fila está
  en `docs/experimentos.md` con la decisión aplicada según D-01 (y, si se
  rechaza, el código archivado en `rechazado/exp19-dos-escalas` y revertido).
- Estado: validado (rechazado, fila 19)

### T-C2: Ponderación temporal mixta
- Objetivo: seguir cambios de forma dentro de la temporada sin perder la
  memoria larga.
- Alcance (incluye / excluye): parámetros `peso_corto: float = 0.0` y
  `xi_corto: float | None = None`. Peso de cada partido:
  `peso = w·exp(−xi_corto·d) + (1 − w)·exp(−xi·d)` con `w = peso_corto`.
- **Verosimilitud exacta**: la actual con ese `peso` (los pesos son constantes
  respecto de theta).
- **Gradiente analítico**: el actual, sin cambios (los pesos entran
  multiplicando; no hay parámetros nuevos en theta). La prueba de gradiente
  existente se repite con pesos mixtos.
- **Límites**: `0 ≤ w ≤ 1`; `xi_corto > xi` si `w > 0` (si no, `ValueError`).
  Nota: `_ajustar_covarianza` usa `peso > 0.05`; con pesos mixtos se mantiene
  ese umbral sobre el peso combinado.
- Rejilla: `w ∈ {0.1, 0.25, 0.5}` × `xi_corto ∈ {0.006, 0.012, 0.025}`, más
  `actual`.
- Archivos: `futbol/modelo/dixon_coles.py`, `tests/test_dixon_coles.py`,
  `docs/experimentos.md`.
- Validación: `test_peso_mixto_con_w_cero_es_el_modelo_actual` (tol 1e-12);
  `test_peso_mixto_con_xi_iguales_es_el_modelo_actual`;
  `test_gradiente_con_pesos_mixtos_coincide_con_diferencias_finitas` (< 1e-5);
  `test_xi_corto_invalido_falla`; suite; corrida de origen móvil.
- Criterio de terminado: igual que T-C1 (rama `rechazado/exp20-peso-mixto` si
  se rechaza).
- Estado: validado (aceptado, fila 20)

### T-C3: Empate reciente (H2) — diagonal inflada con θ ponderado en el tiempo (condicional)
- Condición para ejecutarla (se decide y se documenta **antes** de escribir
  código): con la configuración actual, en los detalles de T-C0,
  `sesgo_S = proporción real de empates − probabilidad media de empate predicha`
  por temporada 2019/20–2025/26 (7 temporadas) es **positivo en ≥ 6 de 7
  temporadas** y el IC 95% del sesgo agrupado (bootstrap por partido) queda
  entero por encima de 0; **y** en T-A3 el sesgo de los 95 partidos es también
  positivo. Si no se cumple: se documenta
  la tabla de sesgos y el motivo en `docs/experimentos.md` y la tarea se marca
  "no ejecutada por condición".
- Diferencia con el experimento 7 (rechazado): allí θ se estimaba con todos
  los partidos y el peso temporal general; aquí θ usa su propia escala
  `xi_empate`, más corta, para seguir el nivel reciente de empates.
- Alcance: parámetros `xi_empate: float | None = None`. Segunda etapa después
  de la covarianza: con la matriz de cada partido `P_i` (la que ya produce
  `_matriz_marcadores`, normalizada) y `D_i = Σ_k P_i(k, k)`:
  - **Verosimilitud**: `P'_i(x, y) = P_i(x, y)·(1 + θ·[x = y]) / (1 + θ·D_i)`;
    `ℓ(θ) = Σ_i w_i·[log(1 + θ·[x_i = y_i]) − log(1 + θ·D_i)]` + constante,
    con `w_i = exp(−xi_empate·d_i)`, solo partidos con `w_i > 0.05`.
  - **Gradiente**: `dℓ/dθ = Σ_i w_i·([x_i = y_i]/(1 + θ) − D_i/(1 + θ·D_i))`.
  - **Límites**: `θ ∈ [−0.3, 0.5]`. La predicción aplica la misma fórmula a la
    matriz.
- Rejilla: `xi_empate ∈ {0.0018, 0.004, 0.008}` más `actual`.
- Validación: `test_theta_cero_es_el_modelo_actual`;
  `test_derivada_theta_coincide_con_diferencias_finitas` (< 1e-5);
  `test_la_matriz_con_theta_suma_uno`; `test_theta_recupera_empates_inflados`
  (datos sintéticos con empates inflados → θ̂ > 0); suite; origen móvil.
- Criterio de terminado: la condición está documentada con su tabla; si se
  ejecuta, igual que T-C1 (`rechazado/exp21-empate-reciente`).
- Estado: no ejecutada por condición (fila 21)

### T-C4: Descanso entre partidos de liga
- Objetivo: medir si los días de descanso explican algo de los goles.
- Limitación a documentar: la base solo tiene Premier y Championship; no hay
  copas ni competiciones europeas, así que el descanso medido es el de liga y
  sobrestima el real de los equipos con Europa.
- Alcance (incluye / excluye):
  - `futbol/descanso.py`: `anotar_descanso(partidos)` calcula, para cada
    partido, los días desde el partido de liga anterior de cada equipo usando
    **solo las fechas del calendario** (jugados o no): la fecha de un partido
    se conoce antes de jugarlo, así que no es fuga. Sin partido anterior en
    30 días (inicio de temporada) → 10.
  - Campos opcionales nuevos en `Partido`: `descanso_local`, `descanso_visitante`
    (None por defecto). `cargar_para_ajuste` no cambia; el backtest y
    `predecir.py` anotan después de cargar (para `proximos`, sobre jugados +
    próximos).
  - Covariable: `z = (clip(dias, 3, 10) − 7) / 7`.
  - Parámetro nuevo en theta (al final): `β`, activo con
    `regularizacion_descanso: float | None = None` (None = desactivado; theta no
    cambia de tamaño).
- **Verosimilitud exacta**: la actual con
  `log λh += β·(z_h − z_a)` y `log λa += β·(z_a − z_h)`, más
  `½·regularizacion_descanso·β²`.
- **Gradiente analítico**: `∂/∂β = −Σ_i peso_i·(d_lh,i − d_la,i)·(z_h,i − z_a,i) + regularizacion_descanso·β`
  (con `d_lh`, `d_la` las de `_objetivo_y_gradiente`). `incertidumbre()` debe
  ignorar β en las combinaciones (o incluirlo con el `z` del partido): la
  prueba lo fija.
- **Límites**: `β ∈ [−0.3, 0.3]`.
- Rejilla: `regularizacion_descanso ∈ {1, 10, 100}` más `actual`.
- Archivos: `futbol/descanso.py`, `futbol/fuentes/base.py`,
  `futbol/modelo/dixon_coles.py`, `futbol/backtest.py` (anotar), tests.
- Validación: `test_descanso_usa_solo_fechas_anteriores`;
  `test_inicio_de_temporada_es_diez`;
  `test_gradiente_con_descanso_coincide_con_diferencias_finitas` (< 1e-5);
  `test_sin_descanso_el_modelo_no_cambia` (tol 1e-12); suite; origen móvil.
- Criterio de terminado: igual que T-C1 (`rechazado/exp22-descanso`).
- Estado: validado (rechazado, fila 22)

### T-C5: Reajuste de `xi` y de la regularización (condicional)
- Condición: solo si T-C1 o T-C2 se aceptaron. Si no, "no ejecutada por
  condición" con el motivo.
- Alcance: rejilla `xi ∈ {0.0014, 0.0018, 0.0025}` × fuerza `{0.25, 0.5, 1}`
  (estilo 16 fijo) sobre la estructura aceptada, con origen móvil (la
  selección por temporada ya incorpora el ajuste de hiperparámetros sin fuga).
- Verosimilitud / gradiente / límites: sin cambios estructurales.
- Validación: suite; corrida de origen móvil.
- Criterio de terminado: fila en `docs/experimentos.md` con la decisión.
- Estado: validado (sin cambios, fila 23)

**Fin de la Fase C → resumen de §11 y esperar conformidad.** Si ningún
experimento se acepta, el resumen lo dice así, con la brecha medida contra el
mercado por temporada, y propone (sin implementar) la fase opcional de datos
externos.

### Fase D — Cierre

### T-D1: Congelar y registrar en paralelo
- Objetivo: que 2026/27 sea la prueba limpia de verdad (D-01).
- Alcance (incluye / excluye):
  - Si hay candidata: archivo versionado `datos/configuraciones.json` con
    `{"actual": {...}, "candidata": {...}}` (kwargs de `DixonColes`), congelado
    por commit **antes** de la primera jornada en que se registre.
  - `proximos --registrar` registra, además de la configuración por defecto,
    cada configuración del archivo con su propia versión (commit +
    hiperparámetros). Cambio de comportamiento de la CLI → decisión D-05 en
    `docs/DECISIONS.md` con conformidad previa.
  - `evaluar` compara las configuraciones en los partidos comunes con
    `evaluacion.comparar` y avisa si n < 100 (regla de D-01).
  - Si no hay candidata: se confirma la actual y la tarea se limita a dejarlo
    escrito.
- Archivos: `datos/configuraciones.json`, `predecir.py`, `futbol/registro.py`,
  tests.
- Validación: `test_registrar_guarda_una_fila_por_configuracion`,
  `test_evaluar_compara_configuraciones_en_partidos_comunes`; suite.
- Criterio de terminado: pruebas y suite pasan; D-05 aprobada o la tarea
  reducida a "configuración actual confirmada".
- Estado: validado

### T-D2: README §6–§7
- Objetivo: dejar el README con los números reales.
- Alcance: actualizar §6–§7 con los resultados de las Fases A y C, el protocolo
  D-01 y cómo se sigue en vivo. Sin adjetivos de mejora que los IC no
  respalden.
- Archivos: `README.md`.
- Validación: cada cifra del README aparece en `docs/experimentos.md` o en una
  salida registrada en `docs/PROGRESS.md`.
- Criterio de terminado: la comprobación anterior da 0 cifras sin fuente.
- Estado: validado

### T-D3: Auditoría final independiente
- Objetivo: revisión de Nivel 3 por alguien que no vio la implementación.
- Alcance: un subagente nuevo (sin este contexto) recibe este plan, `CLAUDE.md`
  y el diff `git diff <commit de T-00>..HEAD`, y revisa: (1) cada criterio de
  terminado, sí/no; (2) fuga de datos (selección por temporada, corte del
  contrafactual, descanso); (3) seguridad de las escrituras en la base
  (transacciones, `INSERT OR IGNORE`, copia de seguridad, ningún DELETE); (4)
  rendimiento (tiempo de la línea base de T-C0 contra el de cada experimento).
- Archivos: informe en `docs/auditoria_v2.md`.
- Validación: el informe existe y cada hallazgo tiene estado (corregido /
  aceptado como limitación).
- Criterio de terminado: 0 hallazgos sin estado.
- Estado: validado

---

## 6. Riesgos y mitigación

| # | riesgo | mitigación |
|---|---|---|
| R1 | **Fuga de datos** en la selección por temporada, el contrafactual o el descanso | Pruebas explícitas (T-C0, T-A3, T-C4); `assert` en la selección; corte por fecha de predicción |
| R2 | **Sobreajuste a lo reciente**: elegir algo porque arregla 2023–2026 | D-01: subtotales 2018–2022 y 2023–2026 siempre; si solo mejora lo reciente, no se adopta sin conformidad |
| R3 | **Hold-out quemado**: 2023/24–2025/26 ya se miraron | D-01 los usa solo como temporadas de origen móvil, nunca como "prueba limpia"; la prueba limpia es 2026/27 en adelante, con configuraciones congeladas |
| R4 | **Escritura en la base real** | Copia de seguridad verificada (T-00), autorización en sesión, transacción, conteos antes/después, nada de DELETE |
| R5 | **Contrato del esquema/versión**: cambiar `hiperparametros()` o renombrar versiones | Opciones nuevas solo aparecen si están activas; el renombrado es D-03; la columna nueva es nullable (D-04) |
| R6 | **Tiempo del backtest**: ~10 candidatos × walk-forward 2002–2026 | Caché por configuración en `resultados/origen_movil/`; cribado con `--refit 28`, confirmación con 7; tiempos medidos en T-C0 |
| R7 | **Muestras en vivo pequeñas** (10–27 partidos) | Siempre con IC; D-01 prohíbe decidir con ellas; comparación de configuraciones solo con ≥ 100 partidos |
| R8 | **La línea base actual se eligió mirando 2001–2023** (exp. 2, 11): para S ≤ 2022/23 tiene ventaja de selección | Sesgo conservador (en contra de los candidatos, nunca a favor); se documenta en la fila de T-C0 |
| R9 | **El bloque v1 lo produjo otro código** (previo a esta rama, otra ingesta) | El contrafactual no lo reproduce exacto: se listan diferencias y se explican (S4) |

## 7. Estrategia de pruebas

- Unitarias con datos sintéticos (`tests/conftest.py`), nunca contra la base
  real ni la red.
- Para cada término nuevo de la verosimilitud: gradiente contra diferencias
  finitas (diferencia relativa < 1e-5) y prueba de "desactivado = modelo
  actual" (tol 1e-12).
- Para el protocolo: pruebas de no-fuga (elección del pasado invariante ante
  cambios del futuro).
- Para la CLI: pruebas de que el comportamiento sin flags nuevos no cambia.
- Integración: ejecuciones reales (solo lectura salvo T-A2) con su salida
  pegada en `docs/PROGRESS.md`.
- La suite completa pasa al final de **cada** tarea.

## 8. Criterios de aceptación del plan

1. `python -m pytest -q` pasa, con más de 130 pruebas (ninguna borrada ni
   marcada como skip/xfail nueva).
2. H1 tiene veredicto numérico en `docs/experimentos.md`.
3. `predecir.py evaluar --csv` produce la hoja que el importador lee sin avisos.
4. El protocolo D-01 está implementado con sus pruebas de no-fuga.
5. Cada experimento de la Fase C tiene fila, decisión y, si se rechazó, rama
   de archivo y código revertido.
6. La configuración actual (y la candidata, si existe) se registran en
   paralelo, o la actual está confirmada por escrito.
7. Auditoría final sin hallazgos abiertos.

## 9. Formato de cierre de cada fase (§11 del manual)

1. Objetivo alcanzado. 2. Funcionalidades implementadas. 3. Archivos creados,
modificados o eliminados. 4. Decisiones y suposiciones adoptadas. 5. Pruebas
ejecutadas, con el comando y su resultado real. 6. Errores encontrados y cómo se
resolvieron. 7. Limitaciones conocidas. 8. Pendientes.

Cada elemento con estado: **implementado / validado / parcialmente validado /
pendiente**. Lo no ejecutado se escribe "no verificado".

## 10. Suposiciones adoptadas

| # | suposición | motivo |
|---|---|---|
| S1 | El separador es una fila sin `Local`/`Visitante` con `Nuevo Metodo` en alguna celda | Comprobado en la hoja real: está en la 4.ª columna (§1.3 bis) |
| S7 | En la evaluación mandan los resultados de la base, no los de la hoja | La base viene de football-data y es la que usan el backtest y `evaluar`; la única discrepancia (Coventry–Hull) se le pregunta al usuario en T-A2 |
| S2 | Origen móvil con ventana creciente desde 2002/03 para elegir | Es la variante estándar y usa todo el pasado; los subtotales 2018–2022 / 2023–2026 cubren el riesgo de lo reciente |
| S3 | La "configuración actual" de D-01 es la fija por defecto (sin selección por temporada) | Es lo que pide el usuario; su sesgo (R8) va en contra de los candidatos |
| S4 | El bloque v1 se generó con el código de `main` anterior a esta rama; `CONFIG_BASE` es su mejor aproximación | Las fechas (28-ago a 8-nov) son anteriores al primer commit del plan anterior (15-nov) |
| S5 | Las 20 filas `5a937c3+sucio` y las 10 `5a937c3` son el mismo modelo | El diff sin commitear (`b344238`) solo toca la salida de `proximos` |
| S6 | El corte de datos en vivo era "partidos jugados hasta el día de la predicción" | `predecir.py` ajusta con todo lo jugado en la base al correr; la base se actualiza a mano, así que puede haber diferencias de un día, que T-A3 lista |
