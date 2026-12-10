import { FaseProyecto, Hito } from '../../../../core/models';
import { TareaLista } from '../../../tareas/data/tareas.model';
import { construirColumnas, construirColumnasPorEstado, tareaAtrasada } from './kanban.utils';

const fase = (id: string, orden: number, ini: string, fin: string): FaseProyecto =>
  ({ id, orden, nombre: `F${orden}`, fecha_inicio_plan: ini, fecha_fin_plan: fin, activo: true }) as FaseProyecto;

const tarea = (id: string, over: Partial<TareaLista>): TareaLista =>
  ({
    id,
    activo: true,
    tarea_padre: null,
    fase: null,
    estado: 'PENDIENTE',
    fecha_inicio_plan: '2026-01-01',
    fecha_fin_plan: '2026-01-31',
    orden: 0,
    ...over,
  }) as TareaLista;

describe('kanban.utils', () => {
  it('agrupa tareas por fase ordenada y crea «Sin fase» solo si hace falta', () => {
    const fases = [fase('b', 2, '2026-02-01', '2026-02-28'), fase('a', 1, '2026-01-01', '2026-01-31')];
    const tareas = [
      tarea('t1', { fase: 'a', estado: 'COMPLETADA' }),
      tarea('t2', { fase: 'b' }),
      tarea('t3', { fase: 'a', tarea_padre: 't1' }),
      tarea('t4', {}),
    ];
    const cols = construirColumnas(fases, tareas, []);
    expect(cols.map((c) => c.fase?.id ?? null)).toEqual(['a', 'b', null]);
    expect(cols[0].tareas.map((t) => t.id)).toEqual(['t1']);
    expect(cols[0].completadas).toBe(1);
    expect(cols[2].tareas.map((t) => t.id)).toEqual(['t4']);
  });

  it('asigna a cada fase los hitos que caen en sus fechas', () => {
    const hito = { id: 'h', activo: true, fecha_plan: '2026-02-10' } as Hito;
    const cols = construirColumnas([fase('a', 1, '2026-01-01', '2026-01-31'), fase('b', 2, '2026-02-01', '2026-02-28')], [], [hito]);
    expect(cols[0].hitos).toEqual([]);
    expect(cols[1].hitos).toEqual([hito]);
  });

  it('marca atrasadas solo las abiertas con fin plan vencido', () => {
    expect(tareaAtrasada(tarea('x', { fecha_fin_plan: '2026-01-05' }), '2026-01-10')).toBe(true);
    expect(tareaAtrasada(tarea('x', { fecha_fin_plan: '2026-01-05', estado: 'COMPLETADA' }), '2026-01-10')).toBe(false);
    expect(tareaAtrasada(tarea('x', { fecha_fin_plan: '2026-01-20' }), '2026-01-10')).toBe(false);
  });

  it('agrupa por estado en el orden del flujo y omite subtareas', () => {
    const cols = construirColumnasPorEstado([
      tarea('t1', { estado: 'EN_PROGRESO' }),
      tarea('t2', { estado: 'COMPLETADA' }),
      tarea('t3', { estado: 'EN_PROGRESO', tarea_padre: 't1' }),
      tarea('t4', { estado: 'PENDIENTE' }),
    ]);
    expect(cols.map((c) => c.estado)).toEqual([
      'PENDIENTE', 'EN_PROGRESO', 'EN_REVISION', 'BLOQUEADA', 'COMPLETADA', 'CANCELADA',
    ]);
    expect(cols.map((c) => c.tareas.length)).toEqual([1, 1, 0, 0, 1, 0]);
  });
});
