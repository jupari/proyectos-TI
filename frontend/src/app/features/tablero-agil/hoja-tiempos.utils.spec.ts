import { RegistroTrabajo } from './data/tablero-agil.model';
import {
  celdaDe,
  construirFilas,
  diasDeSemana,
  lunesDe,
  planearCambios,
  sumarDias,
  totalDia,
  totalFila,
} from './hoja-tiempos.utils';

const trabajo = (id: string, tarea: string, fecha: string, horas: string, extra: Partial<RegistroTrabajo> = {}) =>
  ({
    id,
    tarea,
    tarea_codigo: `T-${tarea}`,
    tarea_nombre: `Tarea ${tarea}`,
    proyecto: 'p1',
    proyecto_codigo: 'PRY-1',
    fecha,
    horas,
    comentario: '',
    estado_aprobacion: 'BORRADOR',
    editable: true,
    ...extra,
  }) as RegistroTrabajo;

describe('fechas de la semana', () => {
  it('encuentra el lunes y los siete días', () => {
    expect(lunesDe('2026-03-04')).toBe('2026-03-02'); // miércoles
    expect(lunesDe('2026-03-08')).toBe('2026-03-02'); // domingo
    expect(lunesDe('2026-03-02')).toBe('2026-03-02');
    expect(diasDeSemana('2026-03-02')).toEqual([
      '2026-03-02', '2026-03-03', '2026-03-04', '2026-03-05', '2026-03-06', '2026-03-07', '2026-03-08',
    ]);
    expect(sumarDias('2026-03-30', 3)).toBe('2026-04-02');
  });
});

describe('construirFilas', () => {
  it('agrupa por tarea y suma las horas del día', () => {
    const filas = construirFilas([
      trabajo('a', '1', '2026-03-02', '2'),
      trabajo('b', '1', '2026-03-02', '1.5', { editable: false, estado_aprobacion: 'APROBADO' }),
      trabajo('c', '2', '2026-03-03', '3'),
    ]);
    expect(filas).toHaveLength(2);
    const celda = celdaDe(filas[0], '2026-03-02');
    expect(celda.total).toBe(3.5);
    expect(celda.editable).toBe(false); // varios registros
    expect(celda.estado).toBe('MIXTO');
    expect(celdaDe(filas[1], '2026-03-03').editable).toBe(true);
    expect(totalDia(filas, '2026-03-02')).toBe(3.5);
    expect(totalFila(filas[0], diasDeSemana('2026-03-02'))).toBe(3.5);
  });

  it('suma las tareas extra sin registros y las celdas vacías son editables', () => {
    const filas = construirFilas([], [{ tarea: '9', codigo: 'T-9', nombre: 'Nueva', proyecto: 'PRY-1' }]);
    expect(filas).toHaveLength(1);
    expect(celdaDe(filas[0], '2026-03-02').editable).toBe(true);
  });
});

describe('planearCambios', () => {
  const filas = construirFilas(
    [
      trabajo('a', '1', '2026-03-02', '2'),
      trabajo('b', '1', '2026-03-03', '4', { editable: false, estado_aprobacion: 'APROBADO' }),
    ],
    [{ tarea: '2', codigo: 'T-2', nombre: 'Otra', proyecto: 'PRY-1' }],
  );

  it('crea, cambia y elimina según lo escrito', () => {
    const { operaciones, errores } = planearCambios(filas, {
      '1|2026-03-02': '3h', // cambia 2 → 3
      '2|2026-03-02': '1d', // crea 8 h
      '1|2026-03-04': '', // vacía y sin registro: nada
    });
    expect(errores).toEqual([]);
    expect(operaciones).toEqual([
      { tipo: 'cambiar', id: 'a', horas: 3 },
      { tipo: 'crear', tarea: '2', fecha: '2026-03-02', horas: 8 },
    ]);
  });

  it('vaciar una celda con registro lo elimina', () => {
    expect(planearCambios(filas, { '1|2026-03-02': '' }).operaciones).toEqual([{ tipo: 'eliminar', id: 'a' }]);
    expect(planearCambios(filas, { '1|2026-03-02': '0' }).operaciones).toEqual([{ tipo: 'eliminar', id: 'a' }]);
  });

  it('ignora lo que no cambió y las celdas bloqueadas', () => {
    const { operaciones } = planearCambios(filas, { '1|2026-03-02': '2', '1|2026-03-03': '9' });
    expect(operaciones).toEqual([]);
  });

  it('marca como error lo ilegible o mayor de 24 horas', () => {
    const { operaciones, errores } = planearCambios(filas, { '2|2026-03-02': 'abc', '2|2026-03-03': '30' });
    expect(operaciones).toEqual([]);
    expect(errores).toEqual(['2|2026-03-02', '2|2026-03-03']);
  });
});
