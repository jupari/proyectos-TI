import { sumarDias } from '../hoja-tiempos.utils';

export interface RangoFechas {
  desde: string;
  hasta: string;
}

/** Los últimos `dias` días terminando en `hoy` (ambos incluidos). */
export function ultimosDias(hoy: string, dias: number): RangoFechas {
  return { desde: sumarDias(hoy, -(dias - 1)), hasta: hoy };
}

/** Del día 1 del mes de `hoy` hasta `hoy`. */
export function mesEnCurso(hoy: string): RangoFechas {
  return { desde: `${hoy.slice(0, 8)}01`, hasta: hoy };
}

/** «lunes 2 de marzo de 2026», sin que la zona horaria corra el día. */
export function etiquetaDia(iso: string): string {
  const [a, m, d] = iso.split('-').map(Number);
  return new Intl.DateTimeFormat('es-CO', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date(a, m - 1, d));
}

/** Avisa de un rango imposible antes de pedirlo al servidor; `null` si está bien. */
export function errorDeRango(desde: string, hasta: string): string | null {
  if (!desde || !hasta) return 'Indique la fecha inicial y la final.';
  if (desde > hasta) return 'La fecha inicial no puede ser posterior a la final.';
  const dias = (Date.parse(hasta) - Date.parse(desde)) / 86_400_000 + 1;
  return dias > 366 ? 'El rango no puede superar 366 días.' : null;
}

/** Porcentaje de `horas` sobre el mayor valor, para dibujar barras comparables. */
export function porcentajeDe(horas: number, maximo: number): number {
  return maximo > 0 ? Math.max(2, Math.round((horas / maximo) * 100)) : 0;
}
