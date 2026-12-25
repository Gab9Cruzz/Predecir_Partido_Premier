# Decisiones no experimentales

Decisiones sobre protocolo, esquema, CLI y datos. Los experimentos del modelo
van en [experimentos.md](experimentos.md). Cada decisión tiene estado:
**propuesta** (esperando conformidad), **aprobada** o **rechazada**, con fecha.

---

## D-01 — Protocolo de evaluación por origen móvil

- Estado: **aprobada** (2026-12-05): el usuario dio conformidad al plan v2
  ("comenzamos con la implementación").
- Contexto: el hold-out 2023/24–2025/26 ya se evaluó una vez
  ([holdout_final.md](holdout_final.md)) y no puede volver a presentarse como
  prueba limpia. El reparto fijo desarrollo/hold-out del plan anterior deja de
  servir para decidir cambios nuevos.

**Decisión.**

1. **Validación por origen móvil.** Para cada temporada S de 2018/19 a
   2025/26, los hiperparámetros (incluida la elección entre "configuración
   actual" y las variantes de un experimento) se eligen **solo** con las
   temporadas anteriores a S (ventana creciente desde 2002/03) y se puntúa S.
   Las predicciones de cada partido siguen siendo walk-forward (modelo ajustado
   con partidos estrictamente anteriores).
2. **Reporte.** RPS por temporada y agregado 2018/19–2025/26, con IC bootstrap
   pareado de 10.000 remuestreos (semilla `20261115`), más los subtotales
   2018/19–2022/23 y 2023/24–2025/26.
3. **Aceptación.** El IC 95% de la diferencia de RPS (procedimiento − configuración
   actual) en el agregado queda entero por debajo de cero.
4. **Sobreajuste a lo reciente.** Si una mejora aparece solo en 2023/24–2025/26
   y empeora 2018/19–2022/23, se reporta así y no se adopta sin conformidad
   del usuario.
5. **Prueba limpia de verdad: 2026/27 en adelante.** Cada configuración
   candidata se congela (commit) y se registra con su versión **antes** de cada
   jornada. Solo se comparan configuraciones con al menos 100 partidos
   comunes. Prohibido elegir una configuración mirando los partidos en vivo.
   2026/27 nunca se puntúa en un backtest.
6. **Cero fuga de datos.** Todo parámetro, feature o calibrador usa solo datos
   anteriores a la fecha del partido (para el descanso: solo fechas del
   calendario, que se conocen de antemano).

**Relación con los candados existentes.** `--protocolo holdout` sigue
exigiendo `--confirmar-holdout` y `scripts/evaluacion_final.py` sigue negándose
a repetir: documentan la evaluación única del plan anterior y no se tocan. El
origen móvil corre por `scripts/origen_movil.py`, que puntúa 2023/24–2025/26
como temporadas más del origen móvil, no como hold-out. Esto **sustituye** la
regla del plan anterior "no volver a evaluar 2023/24–2025/26 para decidir
cambios", por decisión del usuario en el prompt del plan v2.

**Alternativas consideradas.**
- Mantener desarrollo ≤ 2022/23 y esperar a 2026/27: deja la Fase C sin
  evidencia hasta mediados de 2027.
- Origen móvil con ventana fija de k temporadas: más sensible a cambios
  recientes, pero más ruidoso; se puede reportar como análisis secundario.

**Sesgo conocido.** La configuración actual se eligió mirando 2001–2023
(experimentos 2 y 11), así que en las temporadas S ≤ 2022/23 tiene ventaja de
selección frente a los candidatos. El sesgo va en contra de los cambios.

---

## D-02 — `--all` registra por defecto

- Estado: **aprobada** (2026-12-06): el usuario eligió "Registrar, salvo sucio
  (Recommended)", la propuesta tal cual. Implementada en T-B2.
- Contexto: el seguimiento manual se abandona; el registro automático solo
  sirve si no se olvida. Hoy `--all` (= `proximos --jornada`) no registra si no
  se pasa `--registrar`.

**Propuesta.** `--all` registra por defecto; `--no-registrar` lo desactiva.
**Excepción:** si el árbol de git tiene cambios sin commitear en archivos
rastreados (versión `+sucio`), no registra por defecto y lo avisa (con
`--registrar` explícito, sí). `proximos` sin `--jornada` no cambia.

**Alternativas.**
1. Solo el aviso de T-B2, sin cambiar el defecto (cero riesgo de contrato,
   depende de la disciplina).
2. Registrar por defecto también con árbol sucio (más simple, pero mezcla
   versiones de desarrollo con las de producción).

**Riesgo.** Registrar es idempotente (`INSERT OR IGNORE` por partido y
versión) y nunca sobrescribe, así que el peor caso es una versión de más en
`evaluar`.

---

## D-03 — Versiones de la hoja manual en la base

- Estado: **aprobada** (2026-12-05), opción recomendada: el usuario eligió
  "Renombrar, sin v2", que vale como autorización explícita del `UPDATE` de
  las 68 filas (en una transacción, con la copia de seguridad verificada).
- Contexto (verificado en solo lectura): la base ya tiene 68 filas
  `hoja-manual` (el bloque anterior) y 30 automáticas `5a937c3…` que son los
  mismos partidos que el bloque "Nuevo Metodo" de la hoja. El usuario pide las
  versiones `hoja-manual-v1` y `hoja-manual-v2`.

**Dato nuevo (análisis de la hoja revisada, 2026-12-05).** Las 30 filas v2
coinciden con el registro automático `5a937c3…` en todas las probabilidades
(diferencia máxima 0,05 puntos, redondeo). Importar v2 solo duplicaría 30
predicciones idénticas con otra etiqueta.

**Propuesta (recomendada).** Renombrar las 68 filas `hoja-manual` a
`hoja-manual-v1` (un `UPDATE` en una transacción, con copia de seguridad) y
**no** importar v2 (`importar_seguimiento.py --bloques v1`); la auditoría de
transcripción de T-A2 deja constancia de que v2 = registro automático.
Resultado: v1 (68) y las 30 automáticas intactas.

**Alternativas.**
1. Renombrar e importar también v2 (`--bloques v1,v2`): `evaluar` mostraría
   dos bloques idénticos (v2 y el automático).
2. No escribir nada: tratar `hoja-manual` como v1 (cero escrituras; la etiqueta
   no queda como la pidió el usuario).
3. Importar v1 de nuevo como `hoja-manual-v1` sin renombrar: duplica 68
   predicciones con dos etiquetas. **Desaconsejada.**

---

## D-04 — Probabilidad del marcador top en la tabla `predicciones`

- Estado: **aprobada** (2026-12-06): el usuario eligió "Migrar (Recommended)",
  que vale como autorización explícita del `ALTER TABLE`. Aplicada el
  2026-12-06 con copia de seguridad `BD_SQLITE/futbol_predicciones.backup-2026-12-06.db`.
- Contexto: la hoja tiene "Prob. marcador top %", pero la tabla solo guarda el
  marcador (`marcador_top`), no su probabilidad. T-B1 la necesita para
  exportar la hoja completa.

**Propuesta.** `ALTER TABLE predicciones ADD COLUMN p_marcador_top REAL`
(nullable), añadido también a `DDL_PREDICCIONES` y rellenado por `registrar`
desde ese momento. Las filas anteriores quedan vacías (no se inventa). La
migración es idempotente (solo si la columna no existe).

**Alternativa.** No migrar: la columna sale vacía en la exportación.

---

## D-05 — Registro en paralelo de configuraciones congeladas

- Estado: **aprobada** (2026-12-25): "Todo aprobado". Incluye la autorización
  para registrar la candidata en los 10 partidos del 26 y 27 de diciembre.
  T-C5 no cambió sus hiperparámetros.
- Contexto: T-C2 dejó una candidata aceptada por D-01 (`peso_corto` = 0.5,
  `xi_corto` = 0.006) que no se registra en vivo. D-01 (punto 5) pide al menos
  100 partidos comunes, registrados antes de jugarse, para compararla con la
  configuración actual. T-C5 puede cambiar sus hiperparámetros antes de
  congelarla.

**Propuesta.** `datos/configuraciones.json` guarda `actual` y `candidata`,
congeladas por commit. Siempre que `proximos` registre (`--registrar`, o
`--all` según D-02), guarda una fila por partido y configuración, cada una con
su versión. Lo que se muestra en pantalla sigue saliendo de la configuración
actual. `--no-registrar` y la excepción del árbol sucio valen para las dos.
`evaluar` las compara en los partidos comunes y avisa si son menos de 100.

**Alternativas.**
1. Registrar la candidata solo con un flag nuevo: no cambia el comportamiento
   actual, pero depende de acordarse de usarlo.
2. Adoptar ya la candidata como configuración por defecto: más simple, pero
   sin prueba limpia en vivo y con peor ECE 1X2 en el backtest (0.0091 contra
   0.0063).

**Riesgo.** El doble de filas por jornada y un ajuste más por ejecución.
Registrar sigue siendo idempotente y nunca sobrescribe.
