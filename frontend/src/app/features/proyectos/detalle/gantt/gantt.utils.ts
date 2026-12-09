import { FaseProyecto, Hito } from '../../../../core/models';
import { TareaLista } from '../../../tareas/data/tareas.model';
import { PeriodoCronograma } from '../cronograma.utils';

export type FilaGantt =
  | { clase: 'fase'; titulo: string }
  | {
      clase: 'item';
      numero: number;
      nombre: string;
      inicio: string;
      fin: string;
      diasHabiles: number;
      /** Clave para el color de la barra: tipo de tarea, `HITO` o `FINALIZADA`. */
      color: string;
      estado: string;
      tipo: string;
      esHito: boolean;
      /** Subtarea: se muestra con sangría. */
      subtarea: boolean;
    };

function aUtc(iso: string): number {
  const [a, m, d] = iso.slice(0, 10).split('-').map(Number);
  return Date.UTC(a, m - 1, d);
}

/** Días de lunes a viernes entre dos fechas ISO, ambas incluidas (festivos no
 * se descuentan: el sistema no tiene calendario de festivos). */
export function diasHabiles(inicio: string, fin: string): number {
  let n = 0;
  for (let t = aUtc(inicio); t <= aUtc(fin); t += 86_400_000) {
    const dia = new Date(t).getUTCDay();
    if (dia !== 0 && dia !== 6) n++;
  }
  return n;
}

/** Filas del Gantt: una banda por fase seguida de sus tareas (con subtareas) e
 * hitos ordenados por inicio, y una banda «Sin fase» si hay tareas huérfanas.
 * Un hito se agrupa en la fase cuyas fechas lo contienen. */
export function construirFilasGantt(
  fases: readonly FaseProyecto[],
  tareas: readonly TareaLista[],
  hitos: readonly Hito[],
  etiquetaEstadoTarea: (e: string) => string,
  etiquetaTipoTarea: (t: string) => string,
  etiquetaEstadoHito: (e: string) => string,
): FilaGantt[] {
  type Item = Extract<FilaGantt, { clase: 'item' }>;
  const activas = tareas.filter((t) => t.activo);
  const idsFase = new Set(fases.filter((f) => f.activo).map((f) => f.id));

  const aItem = (t: TareaLista): Item => ({
    clase: 'item',
    numero: 0,
    nombre: t.nombre,
    inicio: t.fecha_inicio_plan,
    fin: t.fecha_fin_plan,
    diasHabiles: diasHabiles(t.fecha_inicio_plan, t.fecha_fin_plan),
    color: t.estado === 'COMPLETADA' ? 'FINALIZADA' : t.tipo,
    estado: etiquetaEstadoTarea(t.estado),
    tipo: etiquetaTipoTarea(t.tipo),
    esHito: false,
    subtarea: !!t.tarea_padre,
  });
  const deHito = (h: Hito): Item => ({
    clase: 'item',
    numero: 0,
    nombre: h.nombre,
    inicio: h.fecha_plan,
    fin: h.fecha_plan,
    diasHabiles: 1,
    color: h.estado === 'CUMPLIDO' ? 'FINALIZADA' : 'HITO',
    estado: etiquetaEstadoHito(h.estado),
    tipo: 'Hito',
    esHito: true,
    subtarea: false,
  });
  const ordenar = (items: Item[]): Item[] =>
    items.sort((a, b) => a.inicio.localeCompare(b.inicio) || a.fin.localeCompare(b.fin));

  const filas: FilaGantt[] = [];
  const hitosActivos = hitos.filter((h) => h.activo);
  [...fases]
    .filter((f) => f.activo)
    .sort((a, b) => a.orden - b.orden)
    .forEach((fase) => {
      const items = ordenar([
        ...activas.filter((t) => t.fase === fase.id).map(aItem),
        ...hitosActivos
          .filter((h) => h.fecha_plan >= fase.fecha_inicio_plan && h.fecha_plan <= fase.fecha_fin_plan)
          .map(deHito),
      ]);
      filas.push({ clase: 'fase', titulo: `${fase.orden}. ${fase.nombre}` }, ...items);
    });
  const huerfanas = activas.filter((t) => !t.fase || !idsFase.has(t.fase)).map(aItem);
  if (huerfanas.length > 0) filas.push({ clase: 'fase', titulo: 'Sin fase' }, ...ordenar(huerfanas));

  let n = 0;
  for (const f of filas) if (f.clase === 'item') f.numero = ++n;
  return filas;
}

/** Agrupa las semanas por el mes de su lunes, para el encabezado superior. */
export function agruparMeses(periodos: readonly PeriodoCronograma[]): { etiqueta: string; semanas: number }[] {
  const nombres = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
  const grupos: { etiqueta: string; semanas: number }[] = [];
  for (const p of periodos) {
    const etiqueta = nombres[p.inicio.getUTCMonth()];
    const ultimo = grupos[grupos.length - 1];
    if (ultimo && ultimo.etiqueta === etiqueta) ultimo.semanas++;
    else grupos.push({ etiqueta, semanas: 1 });
  }
  return grupos;
}
