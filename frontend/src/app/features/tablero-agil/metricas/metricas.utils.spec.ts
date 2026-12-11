import { BurndownSprint, FlujoAcumulado, Velocidad } from '../data/tablero-agil.model';
import {
  alcanceCrecio,
  datosBurndown,
  datosFlujo,
  datosVelocidad,
  diaMes,
  filasFlujo,
  textoDias,
} from './metricas.utils';

const burndown = (extra: Partial<BurndownSprint> = {}): BurndownSprint => ({
  sprint: { id: 's', nombre: 'S1', estado: 'ACTIVO', fecha_inicio: '2026-03-02', fecha_fin: '2026-03-04' },
  horas_comprometidas: 20,
  alcance_actual: 20,
  horas_completadas: 10,
  tareas: 2,
  tareas_completadas: 1,
  dias: [
    { fecha: '2026-03-02', ideal: 13.33, restantes: 20 },
    { fecha: '2026-03-03', ideal: 6.67, restantes: 10 },
    { fecha: '2026-03-04', ideal: 0, restantes: null },
  ],
  ...extra,
});

describe('métricas del tablero', () => {
  it('da formato día/mes sin depender de la zona horaria', () => {
    expect(diaMes('2026-03-05')).toBe('05/03');
    expect(diaMes('raro')).toBe('raro');
  });

  it('arma el burndown con la línea ideal y los días futuros vacíos', () => {
    const datos = datosBurndown(burndown(), '#999', '#111');

    expect(datos.labels).toEqual(['02/03', '03/03', '04/03']);
    expect(datos.datasets[0].data).toEqual([13.33, 6.67, 0]);
    expect(datos.datasets[1].data).toEqual([20, 10, null]);
  });

  it('detecta cuándo creció el alcance del sprint', () => {
    expect(alcanceCrecio(burndown())).toBe(false);
    expect(alcanceCrecio(burndown({ alcance_actual: 25 }))).toBe(true);
    expect(alcanceCrecio(burndown({ horas_comprometidas: 0, alcance_actual: 5 }))).toBe(false);
  });

  it('une los sprints cerrados con el que está en curso en la velocidad', () => {
    const fila = (nombre: string, estado: string, c: number, h: number) => ({
      id: nombre,
      nombre,
      estado,
      fecha_fin: null,
      comprometidas: c,
      completadas: h,
      tareas: 1,
      tareas_completadas: 1,
    });
    const v: Velocidad = {
      sprints: [fila('S1', 'CERRADO', 30, 28)],
      en_curso: fila('S2', 'ACTIVO', 20, 5),
      promedio: 28,
    };

    const datos = datosVelocidad(v, '#aaa', '#bbb');

    expect(datos.labels).toEqual(['S1', 'S2 (en curso)']);
    expect(datos.datasets[1].data).toEqual([28, 5]);
  });

  it('apila el flujo acumulado de lo terminado a lo pendiente y omite estados sin tareas', () => {
    const cero = { PENDIENTE: 0, EN_PROGRESO: 0, BLOQUEADA: 0, EN_REVISION: 0, COMPLETADA: 0, CANCELADA: 0 };
    const f: FlujoAcumulado = {
      estados: ['PENDIENTE', 'EN_PROGRESO', 'BLOQUEADA', 'EN_REVISION', 'COMPLETADA', 'CANCELADA'],
      tareas: 2,
      sin_historial: 0,
      dias: [
        { fecha: '2026-03-01', conteos: { ...cero, PENDIENTE: 2 } },
        { fecha: '2026-03-02', conteos: { ...cero, PENDIENTE: 1, EN_PROGRESO: 1 } },
      ],
    };

    const datos = datosFlujo(f);

    expect(datos.datasets.map((d) => d.label)).toEqual(['En progreso', 'Pendiente']);
    expect(datos.datasets[1].data).toEqual([2, 1]);
    expect(filasFlujo(f)[1]).toEqual(['02/03', 0, 0, 0, 0, 1, 1]);
  });

  it('escribe las duraciones en días', () => {
    expect(textoDias(null)).toBe('—');
    expect(textoDias(1)).toBe('1 día');
    expect(textoDias(3)).toBe('3 días');
    expect(textoDias(2.5)).toBe('2,5 días');
  });
});
