import { EstadoTarea, Prioridad, TipoTarea } from '../../../core/models';

export type TipoTablero = 'SCRUM' | 'KANBAN';

export interface ColumnaConfig {
  id: string;
  nombre: string;
  orden: number;
  estado: EstadoTarea;
  limite_wip: number | null;
}

export interface ResumenSprint {
  id: string;
  nombre: string;
  estado: string;
  fecha_inicio: string | null;
  fecha_fin: string | null;
  meta: string;
}

export interface ConfiguracionTablero {
  id: string;
  proyecto: string;
  tipo: TipoTablero;
  duracion_sprint_dias: number;
  horas_por_jornada: string;
  sincronizado_jira: boolean;
  sprint_activo: ResumenSprint | null;
  columnas: ColumnaConfig[];
}

export interface CambioTablero {
  tipo?: TipoTablero;
  duracion_sprint_dias?: number;
  horas_por_jornada?: number;
  columnas?: { id?: string | null; nombre: string; estado: EstadoTarea; limite_wip: number | null }[];
}

export interface Tarjeta {
  id: string;
  codigo: string;
  nombre: string;
  tipo: TipoTarea;
  prioridad: Prioridad;
  estado: EstadoTarea;
  responsable: string | null;
  responsable_nombre: string | null;
  fecha_fin_plan: string;
  horas_estimadas: string;
  horas_ejecutadas: string;
  horas_restantes: string | null;
  avance: string;
  epica_clave: string;
  epica_nombre: string;
  sprint: string | null;
  padre: { id: string; codigo: string; nombre: string } | null;
  vencida: boolean;
  clave_jira: string;
  bloqueada_por_jira: boolean;
  actualizado_en: string;
}

export interface ColumnaTarjetas extends ColumnaConfig {
  total: number;
  excede_wip: boolean;
  tarjetas: Tarjeta[];
}

export interface TableroTarjetas {
  tablero: ConfiguracionTablero;
  sprint: string;
  columnas: ColumnaTarjetas[];
  sin_columna: Tarjeta[];
  mi_recurso: { id: string; nombre: string } | null;
}

export interface FiltrosTablero {
  responsable?: string | null;
  epica?: string | null;
  tipo?: string | null;
  q?: string | null;
  mis_tareas?: boolean;
  sprint?: string | null;
}

export interface MoverTarjetaCuerpo {
  columna: string;
  posicion?: number | null;
  actualizado_en?: string | null;
  nota?: string | null;
}

export interface RegistroTrabajoCuerpo {
  tarea: string;
  fecha: string;
  horas: number;
  comentario?: string;
  horas_restantes?: number | null;
  hora_inicio?: string | null;
  origen?: 'TABLERO' | 'CRONOMETRO';
}

export interface RegistroTrabajo {
  id: string;
  tarea: string;
  tarea_codigo: string;
  tarea_nombre: string;
  proyecto: string;
  proyecto_codigo: string;
  fecha: string;
  horas: string;
  comentario: string;
  estado_aprobacion: string;
  motivo_rechazo?: string;
  editable: boolean;
  advertencias?: string[];
}

export interface ComentarioTarea {
  id: string;
  tarea: string;
  texto: string;
  autor: string | null;
  autor_id: string | null;
  creado_en: string;
  editado_en: string | null;
  puede_editar: boolean;
  puede_eliminar: boolean;
}

export type TipoActividad = 'COMENTARIO' | 'TIEMPO' | 'ESTADO' | 'CREACION' | 'CAMBIO';

/** Una línea del hilo de actividad de la tarea; los campos opcionales dependen del `tipo`. */
export interface ItemActividad {
  tipo: TipoActividad;
  id: string;
  fecha: string;
  autor: string | null;
  texto?: string;
  editado?: boolean;
  horas?: string;
  dia?: string;
  de?: string | null;
  a?: string | null;
  cambios?: { campo: string; antes: string | null; despues: string | null }[];
}

export type EstadoSprint = 'FUTURO' | 'ACTIVO' | 'CERRADO';

export interface Sprint {
  id: string;
  nombre: string;
  estado: EstadoSprint;
  origen: 'APLICACION' | 'JIRA';
  fecha_inicio: string | null;
  fecha_fin: string | null;
  fecha_cierre: string | null;
  meta: string;
  horas_comprometidas: string | null;
  /** Se puede modificar: lo creó la aplicación y no está cerrado. */
  editable: boolean;
}

export interface SprintBacklog extends Sprint {
  total: number;
  completadas: number;
  horas_estimadas: string;
  horas_ejecutadas: string;
  tareas: Tarjeta[];
}

export interface Backlog {
  tablero: ConfiguracionTablero;
  sprints: SprintBacklog[];
  backlog: Tarjeta[];
  terminadas_sin_sprint: number;
}

export interface SprintEntrada {
  nombre: string;
  fecha_inicio?: string | null;
  fecha_fin?: string | null;
  meta?: string;
}

export interface ResultadoCierre {
  sprint: Sprint;
  completadas: number;
  movidas: number;
  destino: Sprint | null;
}

export interface DiaBurndown {
  fecha: string;
  ideal: number;
  /** `null` para los días que todavía no llegan. */
  restantes: number | null;
}

export interface BurndownSprint {
  sprint: { id: string; nombre: string; estado: string; fecha_inicio: string | null; fecha_fin: string | null };
  horas_comprometidas: number;
  alcance_actual: number;
  horas_completadas: number;
  tareas: number;
  tareas_completadas: number;
  dias: DiaBurndown[];
}

export interface FilaVelocidad {
  id: string;
  nombre: string;
  estado: string;
  fecha_fin: string | null;
  comprometidas: number;
  completadas: number;
  tareas: number;
  tareas_completadas: number;
}

export interface Velocidad {
  sprints: FilaVelocidad[];
  en_curso: FilaVelocidad | null;
  promedio: number | null;
}

export interface FlujoAcumulado {
  estados: EstadoTarea[];
  dias: { fecha: string; conteos: Record<EstadoTarea, number> }[];
  tareas: number;
  sin_historial: number;
}

export interface CicloTarea {
  id: string;
  codigo: string;
  nombre: string;
  responsable: string | null;
  fecha_fin: string;
  dias: number;
}

export interface TiempoCiclo {
  dias_ventana: number;
  tareas: number;
  con_ciclo: number;
  sin_dato: number;
  promedio: number | null;
  mediana: number | null;
  maximo: number | null;
  recientes: CicloTarea[];
  tiempo_en_estado: { estado: EstadoTarea; promedio_dias: number }[];
}

/** Cronómetro en marcha del usuario. `ahora` es la hora del servidor, para no depender del reloj
 * del equipo al contar los segundos. */
export interface CronometroActivo {
  tarea: string;
  tarea_codigo: string;
  tarea_nombre: string;
  proyecto: string;
  proyecto_codigo: string;
  iniciado_en: string;
  segundos: number;
  ahora: string;
}

/** Lo que mide el cronómetro al detenerlo, para precargar el registro de tiempo. */
export interface TiempoMedido {
  tarea: string;
  tarea_codigo: string;
  tarea_nombre: string;
  proyecto: string;
  fecha: string;
  hora_inicio: string;
  horas: number;
  recortado: boolean;
}

/** Una actividad (tiempo sobre una tarea) dentro de un día de un recurso. */
export interface ActividadTiempo {
  tarea_id: string | null;
  tarea_codigo: string;
  tarea_nombre: string;
  horas: number;
  comentario: string;
  origen: string;
  origen_etiqueta: string;
  estado_aprobacion: string | null;
  hora_inicio: string | null;
}

export interface PersonaDia {
  recurso_id: string;
  recurso_nombre: string;
  horas: number;
  actividades: ActividadTiempo[];
}

export interface DiaTrabajado {
  fecha: string;
  horas: number;
  recursos: PersonaDia[];
}

export interface TotalRecurso {
  recurso_id: string;
  recurso_nombre: string;
  horas: number;
  dias: number;
}

/** Horas semanales o mensuales: no se pueden repartir por día, así que se listan aparte. */
export interface PeriodoTrabajado extends ActividadTiempo {
  recurso_id: string;
  recurso_nombre: string;
  periodicidad: string;
  periodo_inicio: string;
  periodo_fin: string;
}

export interface TiempoTrabajado {
  desde: string;
  hasta: string;
  total_horas: number;
  dias_con_horas: number;
  dias: DiaTrabajado[];
  por_recurso: TotalRecurso[];
  periodos: PeriodoTrabajado[];
  puede_filtrar_recurso: boolean;
  recurso_aplicado: string | null;
  recursos: { id: string; nombre: string }[];
}
