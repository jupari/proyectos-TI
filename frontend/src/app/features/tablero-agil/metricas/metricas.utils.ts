import { ChartData } from 'chart.js';

import { ETIQUETAS_ESTADO_TAREA, EstadoTarea } from '../../../core/models';
import { BurndownSprint, FlujoAcumulado, Velocidad } from '../data/tablero-agil.model';

/** Color fijo o función que lo resuelve al dibujar (para respetar el tema claro/oscuro). */
export type ColorGrafico = string | (() => string);

/** Un color por estado, los mismos del resumen del proyecto. */
export const COLOR_ESTADO: Record<EstadoTarea, string> = {
  PENDIENTE: '#94a3b8',
  EN_PROGRESO: '#2dd4bf',
  BLOQUEADA: '#dc2626',
  EN_REVISION: '#eab308',
  COMPLETADA: '#16a34a',
  CANCELADA: '#334155',
};

/** Orden de apilado del flujo acumulado: de lo terminado (abajo) a lo pendiente (arriba), como
 * en Jira, para que la banda de «Completada» suba al avanzar el trabajo. */
export const ORDEN_FLUJO: EstadoTarea[] = [
  'COMPLETADA',
  'CANCELADA',
  'EN_REVISION',
  'BLOQUEADA',
  'EN_PROGRESO',
  'PENDIENTE',
];

/** «2026-03-05» → «05/03», sin pasar por `Date` para no depender de la zona horaria. */
export function diaMes(iso: string): string {
  const [, mes, dia] = iso.split('-');
  return mes && dia ? `${dia}/${mes}` : iso;
}

export function datosBurndown(b: BurndownSprint, colorIdeal: ColorGrafico, colorReal: ColorGrafico): ChartData {
  return {
    labels: b.dias.map((d) => diaMes(d.fecha)),
    datasets: [
      {
        label: 'Línea ideal',
        data: b.dias.map((d) => d.ideal),
        borderColor: colorIdeal,
        borderDash: [6, 4],
        backgroundColor: 'transparent',
        pointRadius: 0,
      },
      {
        label: 'Horas que faltan',
        data: b.dias.map((d) => d.restantes),
        borderColor: colorReal,
        backgroundColor: 'transparent',
        spanGaps: false,
        stepped: 'after',
      },
    ],
  };
}

export function filasBurndown(b: BurndownSprint): (string | number)[][] {
  return b.dias.map((d) => [diaMes(d.fecha), d.ideal, d.restantes ?? '—']);
}

export function datosVelocidad(v: Velocidad, colorComprometido: ColorGrafico, colorCompletado: ColorGrafico): ChartData {
  const filas = [...v.sprints, ...(v.en_curso ? [v.en_curso] : [])];
  return {
    labels: filas.map((f) => (f.estado === 'ACTIVO' ? `${f.nombre} (en curso)` : f.nombre)),
    datasets: [
      { label: 'Horas comprometidas', data: filas.map((f) => f.comprometidas), backgroundColor: colorComprometido },
      { label: 'Horas completadas', data: filas.map((f) => f.completadas), backgroundColor: colorCompletado },
    ],
  };
}

export function filasVelocidad(v: Velocidad): (string | number)[][] {
  return [...v.sprints, ...(v.en_curso ? [v.en_curso] : [])].map((f) => [f.nombre, f.comprometidas, f.completadas]);
}

export function datosFlujo(f: FlujoAcumulado): ChartData {
  const estados = ORDEN_FLUJO.filter((e) => f.dias.some((d) => (d.conteos[e] ?? 0) > 0));
  return {
    labels: f.dias.map((d) => diaMes(d.fecha)),
    datasets: estados.map((estado) => ({
      label: ETIQUETAS_ESTADO_TAREA[estado],
      data: f.dias.map((d) => d.conteos[estado] ?? 0),
      borderColor: COLOR_ESTADO[estado],
      backgroundColor: COLOR_ESTADO[estado] + 'cc',
      fill: true,
      pointRadius: 0,
      pointHoverRadius: 4,
    })),
  };
}

export function filasFlujo(f: FlujoAcumulado): (string | number)[][] {
  return f.dias.map((d) => [diaMes(d.fecha), ...ORDEN_FLUJO.map((e) => d.conteos[e] ?? 0)]);
}

/** Texto de una duración en días: «1 día», «3 días», «—» si no hay dato. */
export function textoDias(valor: number | null): string {
  if (valor === null || valor === undefined) return '—';
  const texto = Number.isInteger(valor) ? String(valor) : valor.toFixed(1).replace('.', ',');
  return `${texto} ${valor === 1 ? 'día' : 'días'}`;
}

/** El alcance del sprint creció respecto de lo comprometido al iniciar. */
export function alcanceCrecio(b: BurndownSprint): boolean {
  return b.alcance_actual > b.horas_comprometidas + 0.001 && b.horas_comprometidas > 0;
}
