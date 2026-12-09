import { FaseProyecto, Hito } from '../../../../core/models';
import { TareaLista } from '../../../tareas/data/tareas.model';
import { PeriodoCronograma } from '../cronograma.utils';
import { agruparMeses, construirFilasGantt, diasHabiles } from './gantt.utils';

const id = (s: string) => s;

describe('gantt.utils', () => {
  it('cuenta solo días de lunes a viernes, ambos extremos incluidos', () => {
    expect(diasHabiles('2026-12-09', '2026-12-09')).toBe(1); // miércoles
    expect(diasHabiles('2026-12-14', '2026-12-28')).toBe(11); // lun 14 a lun 28
    expect(diasHabiles('2026-12-12', '2026-12-13')).toBe(0); // fin de semana
  });

  it('arma bandas de fase con tareas e hitos numerados', () => {
    const fase = { id: 'f', orden: 0, nombre: 'Contratación', activo: true, fecha_inicio_plan: '2026-12-09', fecha_fin_plan: '2026-12-11' } as FaseProyecto;
    const tarea = {
      id: 't', activo: true, fase: 'f', tarea_padre: null, nombre: 'Firma', tipo: 'TAREA', estado: 'COMPLETADA',
      fecha_inicio_plan: '2026-12-09', fecha_fin_plan: '2026-12-10',
    } as TareaLista;
    const hito = { id: 'h', activo: true, nombre: 'Acta', estado: 'PENDIENTE', fecha_plan: '2026-12-11' } as Hito;
    const filas = construirFilasGantt([fase], [tarea], [hito], id, id, id);
    expect(filas[0]).toEqual({ clase: 'fase', titulo: '0. Contratación' });
    expect(filas.slice(1).map((f) => (f.clase === 'item' ? [f.numero, f.color, f.esHito] : null))).toEqual([
      [1, 'FINALIZADA', false],
      [2, 'HITO', true],
    ]);
  });

  it('agrupa semanas por mes del lunes', () => {
    const p = (y: number, m: number, d: number) => ({ inicio: new Date(Date.UTC(y, m - 1, d)), fin: new Date(Date.UTC(y, m - 1, d + 6)), etiqueta: '' }) as PeriodoCronograma;
    expect(agruparMeses([p(2026, 11, 30), p(2026, 12, 7), p(2026, 12, 14), p(2027, 1, 4)])).toEqual([
      { etiqueta: 'nov', semanas: 1 },
      { etiqueta: 'dic', semanas: 2 },
      { etiqueta: 'ene', semanas: 1 },
    ]);
  });
});
