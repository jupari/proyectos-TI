import { RegistroTrabajo } from './data/tablero-agil.model';
import { parsearDuracion } from './tablero-agil.utils';

export interface TareaHoja {
  tarea: string;
  codigo: string;
  nombre: string;
  proyecto: string;
}

export interface CeldaHoja {
  trabajos: RegistroTrabajo[];
  /** Suma de las horas del día en la tarea. */
  total: number;
  /** Solo se edita una celda vacía o con un único registro todavía abierto. */
  editable: boolean;
  /** Estado de aprobación común a todo lo de la celda; `MIXTO` si difiere. */
  estado: string | null;
}

export interface FilaHoja extends TareaHoja {
  celdas: Record<string, CeldaHoja>;
}

export type Operacion =
  | { tipo: 'crear'; tarea: string; fecha: string; horas: number }
  | { tipo: 'cambiar'; id: string; horas: number }
  | { tipo: 'eliminar'; id: string };

const partes = (iso: string): [number, number, number] => {
  const [a, m, d] = iso.split('-').map(Number);
  return [a, m, d];
};

function aIso(fecha: Date): string {
  const mes = String(fecha.getMonth() + 1).padStart(2, '0');
  const dia = String(fecha.getDate()).padStart(2, '0');
  return `${fecha.getFullYear()}-${mes}-${dia}`;
}

export function sumarDias(iso: string, dias: number): string {
  const [a, m, d] = partes(iso);
  return aIso(new Date(a, m - 1, d + dias));
}

/** Lunes de la semana que contiene `iso`. */
export function lunesDe(iso: string): string {
  const [a, m, d] = partes(iso);
  const dia = new Date(a, m - 1, d).getDay();
  return sumarDias(iso, dia === 0 ? -6 : 1 - dia);
}

/** Los siete días (lunes a domingo) de la semana que empieza en `lunes`. */
export function diasDeSemana(lunes: string): string[] {
  return Array.from({ length: 7 }, (_, i) => sumarDias(lunes, i));
}

const CELDA_VACIA: CeldaHoja = { trabajos: [], total: 0, editable: true, estado: null };

/** Una fila por tarea con tiempo registrado en la semana, más las `extras` que el usuario sumó para
 * empezar a llenarlas. Las celdas se indexan por fecha (`YYYY-MM-DD`). */
export function construirFilas(trabajos: RegistroTrabajo[], extras: TareaHoja[] = []): FilaHoja[] {
  const filas = new Map<string, FilaHoja>();
  const asegurar = (t: TareaHoja): FilaHoja => {
    let fila = filas.get(t.tarea);
    if (!fila) {
      fila = { ...t, celdas: {} };
      filas.set(t.tarea, fila);
    }
    return fila;
  };

  for (const trabajo of trabajos) {
    const fila = asegurar({
      tarea: trabajo.tarea,
      codigo: trabajo.tarea_codigo,
      nombre: trabajo.tarea_nombre,
      proyecto: trabajo.proyecto_codigo,
    });
    const lista = [...(fila.celdas[trabajo.fecha]?.trabajos ?? []), trabajo];
    const estados = new Set(lista.map((t) => t.estado_aprobacion));
    fila.celdas[trabajo.fecha] = {
      trabajos: lista,
      total: Math.round(lista.reduce((suma, t) => suma + Number(t.horas), 0) * 100) / 100,
      editable: lista.length === 1 && lista[0].editable,
      estado: estados.size === 1 ? lista[0].estado_aprobacion : 'MIXTO',
    };
  }
  for (const extra of extras) asegurar(extra);

  return [...filas.values()].sort(
    (a, b) => a.proyecto.localeCompare(b.proyecto) || a.codigo.localeCompare(b.codigo),
  );
}

export function celdaDe(fila: FilaHoja, dia: string): CeldaHoja {
  return fila.celdas[dia] ?? CELDA_VACIA;
}

/** Texto que se muestra en una celda editable: las horas del registro, o vacío. */
export function textoCelda(celda: CeldaHoja): string {
  return celda.total ? String(celda.total) : '';
}

export function totalDia(filas: FilaHoja[], dia: string): number {
  return Math.round(filas.reduce((suma, f) => suma + celdaDe(f, dia).total, 0) * 100) / 100;
}

export function totalFila(fila: FilaHoja, dias: string[]): number {
  return Math.round(dias.reduce((suma, d) => suma + celdaDe(fila, d).total, 0) * 100) / 100;
}

/** Traduce lo que el usuario escribió en las celdas (`tarea|fecha` → texto) a las operaciones que
 * hay que hacer en el servidor. Ignora las celdas bloqueadas y las que no cambiaron. Una celda
 * ilegible va a `errores` con su clave. */
export function planearCambios(
  filas: FilaHoja[],
  entradas: Record<string, string>,
  horasPorJornada = 8,
): { operaciones: Operacion[]; errores: string[] } {
  const operaciones: Operacion[] = [];
  const errores: string[] = [];
  const porTarea = new Map(filas.map((f) => [f.tarea, f]));

  for (const [clave, texto] of Object.entries(entradas)) {
    const [tarea, fecha] = clave.split('|');
    const fila = porTarea.get(tarea);
    if (!fila) continue;
    const celda = celdaDe(fila, fecha);
    if (!celda.editable) continue;

    const vacio = texto.trim() === '' || Number(texto.trim().replace(',', '.')) === 0;
    const horas = vacio ? 0 : parsearDuracion(texto, horasPorJornada);
    if (horas === null || horas > 24) {
      errores.push(clave);
      continue;
    }
    const existente = celda.trabajos[0];
    if (existente) {
      if (horas === 0) operaciones.push({ tipo: 'eliminar', id: existente.id });
      else if (horas !== Number(existente.horas)) operaciones.push({ tipo: 'cambiar', id: existente.id, horas });
    } else if (horas > 0) {
      operaciones.push({ tipo: 'crear', tarea, fecha, horas });
    }
  }
  return { operaciones, errores };
}
