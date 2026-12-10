import { EstadoTarea, FaseProyecto, Hito } from '../../../../core/models';
import { TareaLista } from '../../../tareas/data/tareas.model';

export interface ColumnaKanban {
  /** `null` = tareas sin fase asignada. */
  fase: FaseProyecto | null;
  tareas: TareaLista[];
  /** Hitos del proyecto cuya fecha plan cae dentro de las fechas de la fase. */
  hitos: Hito[];
  completadas: number;
}

const ESTADOS_CERRADOS = new Set(['COMPLETADA', 'CANCELADA']);

/** Una tarea cuenta como atrasada si sigue abierta y su fin plan ya pasó. */
export function tareaAtrasada(tarea: TareaLista, hoy: string): boolean {
  return !ESTADOS_CERRADOS.has(tarea.estado) && tarea.fecha_fin_plan < hoy;
}

/** Arma una columna por fase (por `orden`) con sus tareas ordenadas por fecha de
 * inicio, más una columna «Sin fase» solo si hay tareas huérfanas. Las subtareas
 * no se listan: viven dentro de su tarea padre. Las fechas son ISO, así que se
 * comparan como texto. */
export function construirColumnas(
  fases: readonly FaseProyecto[],
  tareas: readonly TareaLista[],
  hitos: readonly Hito[],
): ColumnaKanban[] {
  const principales = tareas
    .filter((t) => t.activo && !t.tarea_padre)
    .sort((a, b) => a.fecha_inicio_plan.localeCompare(b.fecha_inicio_plan) || a.orden - b.orden);
  const hitosActivos = hitos.filter((h) => h.activo);

  const columnas: ColumnaKanban[] = fases
    .filter((f) => f.activo)
    .sort((a, b) => a.orden - b.orden)
    .map((fase) => {
      const deFase = principales.filter((t) => t.fase === fase.id);
      return {
        fase,
        tareas: deFase,
        hitos: hitosActivos.filter(
          (h) => h.fecha_plan >= fase.fecha_inicio_plan && h.fecha_plan <= fase.fecha_fin_plan,
        ),
        completadas: deFase.filter((t) => t.estado === 'COMPLETADA').length,
      };
    });

  const ids = new Set(columnas.map((c) => c.fase?.id));
  const sinFase = principales.filter((t) => !t.fase || !ids.has(t.fase));
  if (sinFase.length > 0) {
    columnas.push({
      fase: null,
      tareas: sinFase,
      hitos: [],
      completadas: sinFase.filter((t) => t.estado === 'COMPLETADA').length,
    });
  }
  return columnas;
}

export const ESTADOS_KANBAN: readonly EstadoTarea[] = [
  'PENDIENTE',
  'EN_PROGRESO',
  'EN_REVISION',
  'BLOQUEADA',
  'COMPLETADA',
  'CANCELADA',
];

export interface ColumnaEstado {
  estado: EstadoTarea;
  tareas: TareaLista[];
}

/** Una columna por estado de tarea (en el orden del flujo de trabajo), con las
 * tareas principales activas ordenadas por fecha de inicio. */
export function construirColumnasPorEstado(tareas: readonly TareaLista[]): ColumnaEstado[] {
  const principales = tareas
    .filter((t) => t.activo && !t.tarea_padre)
    .sort((a, b) => a.fecha_inicio_plan.localeCompare(b.fecha_inicio_plan) || a.orden - b.orden);
  return ESTADOS_KANBAN.map((estado) => ({
    estado,
    tareas: principales.filter((t) => t.estado === estado),
  }));
}
