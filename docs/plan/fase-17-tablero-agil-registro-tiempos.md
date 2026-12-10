# Fase 17 — Tablero ágil (Scrum / Kanban) con registro de actividades y tiempos

**Depende de:** fase 7 (tareas), fase 8 (ejecución y aprobación de horas), fase 14 (sprints)
· **Esfuerzo estimado:** 8-11 sesiones · **Rama:** `feature/tablero-agil-registro-tiempos`

## Objetivo

Que el equipo trabaje **dentro de la aplicación** como lo haría en Jira: un tablero por proyecto
(Scrum con backlog y sprints, o Kanban de flujo continuo) donde mueve sus tareas, comenta lo que
hizo y **registra el tiempo invertido** sobre la tarea. Ese tiempo alimenta, sin captura doble,
lo que ya existe: horas ejecutadas de la tarea, costo, aprobación de horas, SPI/CPI y semáforo.

Para los proyectos que ya viven en Jira nada cambia: siguen importándose (fase 14) y su tablero
se ve en modo lectura, para no tener dos fuentes de verdad.

## Lo que se toma de Jira (y lo que no)

| De Jira | En esta aplicación |
|---|---|
| Tablero Scrum: backlog, sprints, planificación, iniciar y cerrar sprint | Sí |
| Tablero Kanban: columnas con límite WIP, flujo continuo | Sí |
| Tarjeta: clave, tipo, prioridad, responsable, estimación, épica, subtareas | Sí (ya existen en `Tarea`) |
| *Log work*: fecha, tiempo invertido («2h 30m»), comentario, tiempo restante | Sí |
| Comentarios y actividad de la incidencia | Sí |
| Burndown, velocidad, diagrama de flujo acumulado, *time in status* | Sí |
| Filtros rápidos (mis tareas, épica, responsable) y búsqueda | Sí |
| Columnas y flujos de trabajo totalmente personalizables por proyecto | **Parcial**: columnas configurables, pero cada una se asocia a un `EstadoTarea` existente |
| Puntos de historia | **No** por ahora: se estima en horas (decisión de la fase 14) |
| Automatizaciones, JQL, campos personalizados | No |

## Situación actual (lo que ya hay y condiciona el diseño)

- `Tarea` ya tiene `estado`, `tipo` (incluye `HISTORIA`), `prioridad`, `responsable`,
  `horas_estimadas`, `horas_ejecutadas` (calculado), `avance`, `sprint`, `epica_*`,
  `tarea_padre` y `orden`. El cambio de estado pasa por `cambiar_estado_tarea` (reglas de
  bloqueo, cierre de subtareas, auditoría).
- `Sprint` existe pero **solo se crea desde Jira**: `id_jira` es obligatorio y único por proyecto.
- `RegistroEjecucion` guarda horas por recurso, proyecto, tarea y **periodo**
  (`DIARIA`/`SEMANAL`/`MENSUAL`), con costo congelado, flujo de aprobación
  (`BORRADOR → ENVIADO → APROBADO/RECHAZADO`) y origen (`MANUAL`/`JIRA`). Tiene una restricción
  única `(recurso, proyecto, tarea, periodicidad, periodo_inicio)`: **no admite dos registros del
  mismo día sobre la misma tarea**, que es justo lo que hace un *log work*.
- Solo cuentan para `horas_ejecutadas` los registros **aprobados**.
- En el detalle del proyecto ya hay un Kanban por fase y por estado con arrastrar y soltar, y un
  Gantt semanal. Se reutilizan como base visual.

## Diseño propuesto

### 1. Configuración del tablero por proyecto

Nuevo modelo **`TableroProyecto`** (uno por proyecto):

- `tipo`: `SCRUM` | `KANBAN`.
- `duracion_sprint_dias` (Scrum, por defecto 14).
- `modo`: `EDITABLE` (proyecto gestionado aquí) | `LECTURA` (proyecto importado de Jira).
  Se calcula por defecto: si el proyecto tiene `clave_jira`, `LECTURA`.

Nuevo modelo **`ColumnaTablero`**: `tablero`, `nombre` («Por hacer», «En curso», «Code review»,
«QA», «Hecho»…), `orden`, `estado` (`EstadoTarea` al que equivale), `limite_wip` (opcional).

- Varias columnas pueden mapear al mismo estado (p. ej. «Code review» y «QA» → `EN_REVISION`).
- La tarea guarda la columna en un campo nuevo `Tarea.columna` (FK opcional). Mover entre
  columnas con el mismo estado solo cambia la columna; mover a una columna de otro estado llama a
  `cambiar_estado_tarea` (se conservan todas sus reglas).
- Al crear un tablero se generan columnas por defecto a partir de `EstadoTarea`.

### 2. Sprints creados en la aplicación (Scrum)

Cambios en `Sprint`:

- `id_jira` pasa a **opcional**; la restricción única se aplica solo cuando no es nulo.
- Nuevo `origen`: `APLICACION` | `JIRA`. Los de Jira siguen siendo de solo lectura.
- Acciones: crear, **iniciar** (solo uno activo por proyecto), **cerrar** (las tareas
  sin terminar vuelven al backlog o pasan al siguiente sprint, a elección), con auditoría.
- Al iniciar se guarda una **foto del compromiso** (horas estimadas comprometidas) para el
  burndown y la velocidad.

Backlog = tareas del proyecto con `sprint = null` y no cerradas, ordenadas por `orden`
(se reordena arrastrando).

### 3. Registro de actividades y tiempos (*worklog*)

Nuevo modelo **`RegistroTrabajo`** (un *log work* de Jira):

- `tarea`, `recurso`, `fecha`, `horas` (> 0, admite fracciones: «1h 30m» = 1.5),
  `comentario`, `hora_inicio` opcional, `origen` (`TABLERO` | `CRONOMETRO`).
- Opcional en el mismo formulario: **tiempo restante** de la tarea (como en Jira), que actualiza
  una nueva `Tarea.horas_restantes`.

**Integración con la ejecución existente** (para no romper costo ni aprobación):

- Cada `RegistroTrabajo` se **consolida** en un `RegistroEjecucion` diario
  (`periodicidad=DIARIA`, `origen=TABLERO`, nuevo valor de `OrigenRegistro`) por
  `(recurso, proyecto, tarea, fecha)`. El servicio suma las horas de los *worklogs* del día y
  actualiza ese registro; si se borran todos, lo anula.
- Así se respeta la restricción única actual, el costo se sigue congelando con la tarifa del
  recurso y la aprobación funciona igual (se aprueba el consolidado del día, mostrando sus
  *worklogs* como detalle).
- Si el consolidado ya está **aprobado**, un *worklog* nuevo de ese día crea un consolidado
  adicional en `BORRADOR` (requiere ampliar la restricción única con `origen`/`estado`) **o** se
  bloquea la edición de días aprobados. → Decisión pendiente (ver abajo).

Reglas:

- Solo el recurso asignado a la tarea o un gestor del proyecto registra tiempo.
- No se registra tiempo en tareas `CANCELADA` ni en proyectos cerrados ni en modo `LECTURA`.
- Registrar tiempo en una tarea `PENDIENTE` la pasa a `EN_PROGRESO` (mismo comportamiento que Jira).
- Aviso, no bloqueo, cuando las horas superan la estimación.

**Cronómetro** (opcional, fase final): botón «Iniciar» en la tarjeta; al detenerlo abre el
formulario de *log work* con el tiempo precargado. Un cronómetro activo por usuario, guardado en
el servidor para sobrevivir a recargas.

### 4. Comentarios y actividad

Nuevo modelo **`ComentarioTarea`** (`tarea`, `autor`, `texto`, editado/eliminado lógico) y una
pestaña «Actividad» en la tarea que mezcla comentarios, *worklogs* y cambios de estado
(estos últimos ya se registran en auditoría con `registrar_evento`).

### 5. Métricas

- **Burndown del sprint**: horas restantes por día (de `horas_restantes`, o estimadas −
  ejecutadas si no hay restante) frente a la línea ideal.
- **Velocidad**: horas completadas por sprint, últimos 6 sprints.
- **Flujo acumulado** (Kanban): tareas por columna por día. Requiere una foto diaria
  (`InstantaneaTablero`) generada por tarea programada o al primer acceso del día.
- **Tiempo de ciclo / *time in status***: desde la auditoría de cambios de estado.
- **Hoja de tiempos** («Mis horas de la semana»): cuadrícula tarea × día, editable, que crea o
  ajusta *worklogs*. Reemplaza o complementa la pantalla actual «Mi registro».

## Interfaz (frontend)

Nueva ruta **`/proyectos/:id/tablero`** (y acceso desde una pestaña del detalle del proyecto):

- **Scrum**: barra superior con el sprint activo (nombre, fechas, días restantes, botón
  «Cerrar sprint»), tablero de columnas, y una vista **Backlog** con el sprint activo, los
  sprints futuros y el backlog, donde se arrastran tareas entre ellos y se reordenan.
- **Kanban**: columnas con contador y límite WIP (la columna se marca en rojo al superarlo).
- **Tarjeta**: clave, nombre, tipo (icono), prioridad, responsable (iniciales), épica,
  horas registradas / estimadas con barra, subtareas `n/m`, marca de vencida.
- **Panel lateral de la tarea** (como el de Jira, sin salir del tablero): descripción, datos,
  subtareas, *Log work*, comentarios y actividad.
- **Filtros rápidos**: «Solo mis tareas», responsable, épica, tipo, texto; agrupar por
  ninguno / responsable / épica (*swimlanes*).
- **Formulario *Log work***: tiempo en formato Jira («3h 30m», «1d» = jornada configurable),
  fecha, comentario y tiempo restante.
- Arrastrar y soltar con alternativa por teclado / menú «Mover a» (ya probado en el Kanban actual).
- Se reutiliza `@angular/cdk/drag-drop` en vez del HTML5 nativo para soportar táctil y
  reordenar dentro de la columna (nueva dependencia).

## API (resumen)

| Método y ruta | Uso |
|---|---|
| `GET/PUT /proyectos/{id}/tablero/` | Configuración y columnas |
| `GET /proyectos/{id}/tablero/tarjetas/?sprint=&filtros` | Tarjetas agrupadas por columna |
| `POST /tareas/{id}/mover/` | `{columna, orden, sprint?}`; valida WIP y estado |
| `POST /tareas/reordenar-backlog/` | Orden del backlog |
| `CRUD /sprints/` + `POST /sprints/{id}/iniciar/`, `/cerrar/` | Sprints de la aplicación |
| `CRUD /tareas/{id}/registros-trabajo/` | *Worklogs* |
| `GET /registros-trabajo/?recurso=&semana=` | Hoja de tiempos |
| `CRUD /tareas/{id}/comentarios/` | Comentarios |
| `GET /sprints/{id}/burndown/`, `GET /proyectos/{id}/velocidad/`, `/flujo-acumulado/` | Métricas |

Permisos: se reutilizan los roles actuales (gestor del proyecto, recurso asignado, consulta);
todas las escrituras quedan en auditoría.

## Fases de entrega

1. **Modelo y migraciones**: `TableroProyecto`, `ColumnaTablero`, `Tarea.columna`,
   `Tarea.horas_restantes`, `Sprint.origen` e `id_jira` opcional, `RegistroTrabajo`,
   `ComentarioTarea`, `OrigenRegistro.TABLERO`. Columnas por defecto para proyectos existentes.
   Pruebas de modelo.
2. **Servicios y API de tablero**: mover tarjeta (WIP, estados, orden), backlog, sprints
   (crear / iniciar / cerrar). Pruebas de servicio y de permisos.
3. **Worklog integrado**: servicio de consolidación en `RegistroEjecucion`, reglas, API y
   pruebas (incluye costo, aprobación y recálculo de `horas_ejecutadas`).
4. **Frontend del tablero**: ruta, columnas, tarjetas, filtros, *swimlanes*, arrastrar y soltar,
   panel lateral.
5. **Frontend Scrum**: backlog, planificación, iniciar y cerrar sprint.
6. **Log work, comentarios y actividad** en el panel lateral y en el detalle de la tarea.
7. **Hoja de tiempos semanal** y ajuste de «Mi registro» y de la bandeja de aprobación para
   mostrar el detalle de *worklogs*.
8. **Métricas**: burndown, velocidad, flujo acumulado y tiempo de ciclo.
9. **Cronómetro** (opcional).

Cada fase se sube por separado a esta rama con su CI en verde; la rama se integra a `master`
cuando las fases 1-6 estén completas (mínimo usable).

## Decisiones pendientes

1. **Días ya aprobados**: ¿se permite registrar más tiempo en un día cuyo consolidado ya fue
   aprobado (genera un registro adicional a aprobar) o se bloquea?
2. **Aprobación**: ¿el tiempo del tablero pasa por aprobación como hoy, o se aprueba
   automáticamente para ciertos roles?
3. **Proyectos de Jira**: ¿solo lectura (propuesto) o se permite registrar tiempo aquí además de
   Tempo? Lo segundo arriesga horas duplicadas.
4. **Columnas**: ¿columnas configurables por proyecto (propuesto) o fijas según `EstadoTarea`?
5. **Puntos de historia**: se mantiene la estimación en horas; confirmar que no se necesitan.
6. **Jornada**: cuántas horas equivale «1d» en el formulario (propuesto: 8 h, configurable).
7. **Relación con el Kanban actual** del detalle del proyecto: ¿se reemplaza por el tablero
   nuevo o se mantiene como vista de seguimiento para la gerencia?

## Riesgos

- **Restricción única de `RegistroEjecucion`**: la consolidación diaria la respeta, pero
  cambiarla (decisión 1) exige migración y revisar la importación de Tempo, que depende de ella.
- **Doble fuente con Jira**: si un proyecto se gestiona aquí y luego se vincula a Jira, la
  importación pisaría estados. La importación debe ignorar proyectos con tablero `EDITABLE`.
- **Rendimiento**: tableros con cientos de tarjetas. El endpoint de tarjetas debe traer todo en
  una consulta con `select_related` y paginar el backlog.
- **Concurrencia**: dos personas moviendo la misma tarjeta. Se valida con `actualizado_en`
  (bloqueo optimista) y se devuelve 409 para que el frontend recargue.
- **Plan gratuito de Render**: la foto diaria para el flujo acumulado necesita una tarea
  programada; si no hay *cron*, se genera en el primer acceso del día.
