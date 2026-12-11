# Fase 17 — Tablero ágil (Scrum / Kanban) con registro de actividades y tiempos

**Depende de:** fase 7 (tareas), fase 8 (ejecución y aprobación de horas), fase 14 (sprints)
· **Esfuerzo estimado:** 8-11 sesiones · **Rama:** `feature/tablero-agil-registro-tiempos`

## Objetivo

Que el equipo trabaje **dentro de la aplicación** como lo haría en Jira: un tablero por proyecto
(Scrum con backlog y sprints, o Kanban de flujo continuo) donde mueve sus tareas, comenta lo que
hizo y **registra el tiempo invertido** sobre la tarea. Ese tiempo alimenta, sin captura doble,
lo que ya existe: horas ejecutadas de la tarea, costo, aprobación de horas, SPI/CPI y semáforo.

Los proyectos que viven en Jira siguen importándose (fase 14). Su tablero muestra las tareas
importadas sin permitir cambiarles lo que Jira controla (estado, sprint, responsable,
estimación), pero **sí se puede registrar tiempo y crear actividades propias** en ellos.

## Usuario principal: el recurso

La aplicación la usarán sobre todo **los recursos registrados** para dos cosas:

1. **Crear nuevas actividades** dentro de un proyecto en el que están asignados.
2. **Registrar las horas** que dedicaron a esas actividades (y a las que ya tenían asignadas).

Por eso el flujo del recurso es el que manda en el diseño de la interfaz:

- Entra a **«Mi tablero»** (sus tareas de todos sus proyectos) o al tablero de un proyecto.
- Botón **«+ Actividad»** (en la columna «Por hacer» o arriba del tablero): formulario corto con
  proyecto (solo los suyos), nombre, tipo (por defecto `ACTIVIDAD`), fase opcional, horas
  estimadas, fechas (por defecto hoy → hoy) y, si el proyecto ya está en ejecución, el motivo
  (regla actual `marcar_creacion_durante_ejecucion`). Queda como responsable el propio recurso.
- Sobre la tarjeta, **«Registrar tiempo»**: «2h 30m», fecha, comentario y tiempo restante.
- Ve en la tarjeta y en «Mis horas de la semana» lo registrado y en qué estado de aprobación está.

Reglas de alcance para el rol `RECURSO`:

- Solo crea actividades en proyectos donde tiene una **asignación activa** (hoy el permiso de
  creación no lo valida para este rol: se corrige en esta fase).
- Solo edita y mueve sus propias tareas; registra tiempo solo en tareas suyas.
- No ve costos ni tarifas.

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
- `sincronizado_jira`: se calcula (el proyecto tiene `clave_jira`). En ese caso las tareas con
  `clave_jira` no se pueden mover ni editar en lo que Jira controla; las actividades creadas en
  la aplicación (sin `clave_jira`) sí, y en todas se puede registrar tiempo.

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
- **Todo el tiempo del tablero pasa por aprobación**, como las horas manuales de hoy. El
  consolidado se crea en `BORRADOR` y el recurso lo envía (o se envía al cerrar la semana en la
  hoja de tiempos); el líder o la PMO lo aprueba en la bandeja actual, viendo los *worklogs*.
- **Se puede registrar más tiempo en un día ya aprobado**: el nuevo *worklog* no toca el
  consolidado aprobado, sino que crea otro consolidado del mismo día en `BORRADOR` que se aprueba
  aparte. Para eso la restricción única de `RegistroEjecucion` pasa a ser **condicional**: solo
  impide dos registros abiertos (no aprobados) para la misma combinación
  `(recurso, proyecto, tarea, periodicidad, periodo_inicio)`. Los aprobados pueden ser varios.
- Un *worklog* cuyo consolidado está aprobado ya no se edita ni se borra (se corrige con otro
  registro); uno en `BORRADOR` o `RECHAZADO` sí.

Reglas:

- Solo el recurso asignado a la tarea o un gestor del proyecto registra tiempo.
- No se registra tiempo en tareas `CANCELADA` ni en proyectos cerrados.
- En proyectos sincronizados con Jira se registra tiempo igual que en los demás. Si la misma
  persona también lo registra en Tempo, habría horas duplicadas: el formulario lo advierte, y la
  importación de Tempo marca como posible duplicado un registro del mismo recurso, tarea y día
  que ya tenga horas del tablero (para que el aprobador decida).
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
- **Formulario *Log work***: tiempo en formato Jira («3h 30m», «1d» = 8 h), fecha, comentario
  y tiempo restante.
- **«Mi tablero»** (ruta `/mi-tablero`): las tareas del recurso en todos sus proyectos, con el
  mismo tablero, «+ Actividad» y «Registrar tiempo». Es la entrada por defecto del rol `RECURSO`.
- El **Kanban actual del detalle del proyecto** (por fase y por estado) y el Gantt se mantienen
  como **vista de seguimiento para la gerencia**; el tablero nuevo es la herramienta de trabajo
  del equipo.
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

El orden prioriza el uso principal (el recurso crea actividades y registra horas), así que el
primer entregable usable llega en la fase 4.

1. **Modelo y migraciones**: `TableroProyecto`, `ColumnaTablero`, `Tarea.columna`,
   `Tarea.horas_restantes`, `Sprint.origen` e `id_jira` opcional, `RegistroTrabajo`,
   `ComentarioTarea`, `OrigenRegistro.TABLERO`, restricción única condicional en
   `RegistroEjecucion`. Columnas por defecto para los proyectos existentes. Pruebas de modelo.
2. **Worklog integrado y alcance del recurso**: servicio de consolidación en
   `RegistroEjecucion` (incluye días ya aprobados), envío a aprobación, reglas, API; corrección
   del permiso de creación de tareas del rol `RECURSO` (solo proyectos con asignación activa).
   Pruebas de costo, aprobación, recálculo de `horas_ejecutadas` y permisos.
3. **Servicios y API de tablero**: tarjetas por columna, mover tarjeta (WIP, estados, orden,
   tareas de Jira bloqueadas), configuración de columnas.
4. **Frontend «Mi tablero» y tablero del proyecto (Kanban)**: columnas, tarjetas, filtros,
   arrastrar y soltar, «+ Actividad» y «Registrar tiempo». **← Primer entregable usable.**
5. **Hoja de tiempos semanal** y ajuste de «Mi registro» y de la bandeja de aprobación para
   mostrar el detalle de *worklogs* y los posibles duplicados con Tempo.
6. **Panel lateral de la tarea**: comentarios y actividad.
7. **Scrum**: API y frontend de backlog, sprints (crear / iniciar / cerrar) y planificación.
8. **Configuración de columnas** en la interfaz (nombre, orden, estado, límite WIP).
9. **Métricas**: burndown, velocidad, flujo acumulado y tiempo de ciclo.
10. **Cronómetro** (opcional).

Cada fase se trabaja en esta rama con su CI en verde. Se integra a `master` al terminar la fase 4
(mínimo usable) y luego por fases.

## Avance

- **Fase 1 (hecha):** modelos y migraciones; tablero Kanban con columnas por defecto para
  proyectos nuevos y existentes.
- **Fase 2 (hecha):** `apps/ejecucion/trabajo.py` (consolidación del tiempo en el registro
  diario) y la API `registros-trabajo/` (crear, cambiar, eliminar y `enviar`). Reglas aplicadas:
  el tiempo nuevo se suma al consolidado abierto; un día aprobado recibe más tiempo en otro
  consolidado; un día enviado a aprobación no admite cambios hasta que se resuelva; los
  consolidados del tablero no se editan por la API de registros de ejecución; un registro manual
  que cubre el día bloquea y lo importado de Jira solo advierte. Un recurso solo crea
  actividades en proyectos donde tiene una asignación activa.

- **Fase 3 (hecha):** `apps/tareas/tablero.py` y la API:
  `GET/PUT /proyectos/{id}/tablero/` (configuración y columnas),
  `GET /proyectos/{id}/tablero/tarjetas/` (por columna, con filtros: sprint, responsable, épica,
  tipo, texto y «mis tareas») y `POST /tareas/{id}/mover/` (columna, posición, límite WIP,
  cambio de estado, 409 si la tarjeta cambió). Una **tarjeta es una tarea hoja** (sin subtareas
  activas) y la tarea padre aparece como contexto; las tareas de Jira no se mueven aquí. Nuevo
  campo `Tarea.orden_tablero` para el orden dentro de la columna.

- **Fase 4 (hecha):** frontend en `features/tablero-agil`.
  - `/mi-tablero`: entrada por defecto de quien solo tiene el rol RECURSO. Elige uno de sus
    proyectos y abre su tablero con «solo mis tareas».
  - `/proyectos/:id/tablero`: tablero del proyecto, con acceso desde el botón «Tablero de trabajo»
    del detalle. Columnas configurables con contador y límite WIP, filtros rápidos (texto,
    responsable, tipo, épica, solo mis tareas) y tarjetas con horas, vencida, épica y padre.
  - Arrastrar y soltar nativo (como el Kanban de gestión), con «Mover a» para teclado y táctil,
    actualización optimista y reversión si el servidor rechaza. Bloqueada pide el motivo.
  - «+ Actividad» y «Registrar tiempo» (formato Jira: `2h 30m`, `1d` = jornada del tablero).
  - La respuesta de tarjetas incluye `mi_recurso` para asignar la actividad al usuario.
  - Se usa el arrastrar y soltar nativo y no `@angular/cdk`, para no agregar una dependencia; el
    reordenamiento dentro de la columna sí está soportado.

- **Fase 5 (hecha):**
  - **Hoja de tiempos** (`/ejecucion/hoja`, «Mis horas de la semana»): cuadrícula tarea × día sobre
    el tiempo registrado en las tareas. Cada celda crea, ajusta o elimina el registro del día; lo
    enviado o aprobado, o con varios registros, queda bloqueado. Admite `2h 30m`, `90m`, `1d`.
    Permite agregar una de las tareas abiertas del usuario y «Enviar semana a aprobación».
  - **Mi registro:** lo que viene del tablero se muestra bloqueado (marca «T») y remite a la hoja.
  - **Bandeja de aprobación:** el registro trae `trabajos` (detalle del tiempo que lo compone) y
    `posible_duplicado` (horas del tablero y de Jira/Tempo sobre la misma tarea y fechas, sin contar
    lo rechazado). La pantalla muestra «Ver detalle» y el aviso; la decisión es del aprobador.

- **Fase 6 (hecha):**
  - **API** (`apps/tareas/actividad.py`): `GET/POST /tareas/{id}/comentarios/`,
    `PATCH/DELETE /tareas/{id}/comentarios/{comentario_id}/` y `GET /tareas/{id}/actividad/`.
    Comenta quien tenga rol ADMIN, PMO, LIDER o RECURSO sobre una tarea que ve (CONSULTA solo lee);
    edita solo el autor; elimina el autor o la PMO (eliminación lógica).
  - **Hilo de actividad:** mezcla comentarios, tiempo registrado (un recurso solo ve el propio),
    creación, cambios de estado y cambios de datos. Los cambios que hace el sistema solo (horas
    ejecutadas, avance, columna, orden, fechas reales) no se muestran.
  - **Panel lateral** (`app-panel-tarea`, en el tablero al pulsar el nombre de la tarjeta): datos,
    descripción, subtareas, «Registrar tiempo», comentarios (publicar, editar, eliminar) y actividad.
  - `horas_restantes` ahora se devuelve en el listado y el detalle de tareas.
- **Fase 7 (hecha):**
  - **API** (`apps/tareas/sprints.py`): `GET proyectos/{id}/backlog/`, `PUT .../backlog/reordenar/`,
    `GET/POST proyectos/{id}/sprints/`, `POST .../sprints/asignar/`, `PATCH/DELETE sprints/{id}/`,
    `POST sprints/{id}/iniciar/` y `POST sprints/{id}/cerrar/`. Solo ADMIN, PMO o el líder del
    proyecto gestionan sprints; los sprints solo se crean si el tablero es Scrum.
  - **Reglas:** solo un sprint activo por proyecto; iniciar exige al menos una tarea y guarda las
    horas comprometidas; al cerrar, lo no terminado vuelve al backlog o pasa a un sprint futuro;
    solo se elimina un sprint futuro. Las tareas y sprints de Jira no se tocan aquí.
  - **Pantalla** (`app-backlog-tablero`): pestañas «Tablero | Backlog» en un proyecto Scrum, sprints
    y backlog con arrastrar y soltar o «Mover a…», crear, editar, iniciar y completar sprints, y
    botón para cambiar el proyecto entre Scrum y Kanban. El tablero muestra el sprint activo.
- **Fase 8 (hecha):** botón «Configurar tablero» (solo ADMIN, PMO o líder del proyecto) con una
  ventana (`app-configurar-tablero`) para renombrar, agregar, quitar y reordenar columnas, elegir el
  estado que representa cada una, poner el límite de tareas en curso, y ajustar la duración del
  sprint y las horas de la jornada. Valida en pantalla las mismas reglas del servidor (nombres
  únicos, al menos una columna de Pendiente, En progreso y Completada). Usa el `PUT` existente.
- **Fase 9 (hecha):** pestaña «Métricas» en el tablero de trabajo (Scrum y Kanban). Todo se calcula
  en el servidor (`apps/tareas/metricas.py`) con lo que ya se guarda, sin foto diaria ni tarea
  programada: la bitácora de cambios de estado, las fechas de las tareas y el tiempo registrado.
  - `GET /sprints/{id}/burndown/`: horas que faltan por día frente a la línea ideal (solo días
    hábiles). Parte de las horas comprometidas al iniciar y resta las horas estimadas de cada
    tarea el día que se completa; avisa si el alcance creció.
  - `GET /proyectos/{id}/velocidad/`: horas comprometidas y completadas de los últimos 6 sprints
    cerrados, más el sprint en curso y el promedio.
  - `GET /proyectos/{id}/flujo-acumulado/?dias=`: tareas por estado y por día, reconstruidas desde
    los cambios de estado. Las tareas que cambian fuera de la aplicación (importación de Jira) no
    dejan historial: se cuentan con su estado actual desde que se crearon.
  - `GET /proyectos/{id}/tiempo-ciclo/?dias=`: días de «En progreso» a «Completada» (promedio,
    mediana, máximo, últimas tareas) y tiempo promedio en cada estado.
  - Las cifras cubren las tareas que el usuario ve (un recurso ve las de sus proyectos asignados).
- **Fase 10 (hecha):** cronómetro.
  - **Servidor** (`apps/ejecucion/cronometro.py`, modelo `CronometroTrabajo`): un cronómetro por
    recurso, guardado en el servidor para que sobreviva a recargar. `GET/POST/DELETE /cronometro/`
    (consultar, iniciar, descartar) y `POST /cronometro/detener/`. Iniciar usa las mismas reglas
    que registrar tiempo (un RECURSO solo en sus tareas; sin tareas canceladas ni proyectos
    cerrados) y falla con 409 si ya hay otro en marcha.
  - **Detener** borra el cronómetro y devuelve lo medido: minutos completos hacia arriba (mínimo
    uno), con tope de 24 h (`recortado`), más la fecha y la hora de inicio.
  - **Registro:** `POST /registros-trabajo/` acepta `origen` (`TABLERO` por omisión, o
    `CRONOMETRO`), y el tiempo del cronómetro se guarda con ese origen y su `hora_inicio`.
  - **Pantalla:** botón «▶ Iniciar» en las tarjetas del propio usuario; una franja arriba del
    tablero con el contador, «Detener y registrar» y «Descartar». Al detener se abre «Registrar
    tiempo» con el tiempo precargado, que se puede ajustar. Si se cierra sin registrar, se descarta.

## Decisiones tomadas

1. **Días ya aprobados**: se puede registrar más tiempo; genera un consolidado adicional que se
   aprueba aparte.
2. **Aprobación**: todo el tiempo del tablero pasa por la aprobación actual.
3. **Proyectos de Jira**: también se registra tiempo aquí (con aviso y detección de posibles
   duplicados con Tempo). Lo que Jira controla de sus tareas sigue siendo de solo lectura.
4. **Columnas**: configurables por proyecto, cada una asociada a un estado de tarea.
5. **Estimación**: en horas, sin puntos de historia.
6. **Jornada**: «1d» = 8 horas.
7. **Kanban actual del detalle del proyecto**: se mantiene como vista de seguimiento para la
   gerencia; el tablero nuevo es para el trabajo del equipo.
8. **Usuario principal**: los recursos registrados, que crean actividades en sus proyectos y
   registran las horas dedicadas.

## Riesgos

- **Restricción única de `RegistroEjecucion`**: pasa a ser condicional (decisión 1). Exige
  migración y revisar la importación de Tempo y la carga manual, que hoy dependen de ella.
- **Horas duplicadas con Tempo** (decisión 3): la detección solo marca posibles duplicados; la
  decisión final queda en el aprobador.
- **Tareas de Jira editadas aquí**: si se movieran en la aplicación, la siguiente importación las
  pisaría. Por eso se bloquea mover o editar lo que Jira controla.
- **Volumen de actividades**: si los recursos crean muchas actividades pequeñas, el tablero y la
  aprobación se vuelven pesados. Mitigación: filtros, «Mi tablero» por defecto y aprobación por
  semana en bloque.
- **Rendimiento**: tableros con cientos de tarjetas. El endpoint de tarjetas debe traer todo en
  una consulta con `select_related` y paginar el backlog.
- **Concurrencia**: dos personas moviendo la misma tarjeta. Se valida con `actualizado_en`
  (bloqueo optimista) y se devuelve 409 para que el frontend recargue.
- **Plan gratuito de Render**: la foto diaria para el flujo acumulado necesita una tarea
  programada; si no hay *cron*, se genera en el primer acceso del día.
