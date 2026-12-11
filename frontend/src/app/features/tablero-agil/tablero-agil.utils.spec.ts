import { Tarjeta } from './data/tablero-agil.model';
import {
  ColumnaEdicion,
  diasRestantes,
  excedeEstimacion,
  formatearDuracion,
  formatoReloj,
  iniciales,
  mensajeDeError,
  moverEnColumnas,
  moverColumna,
  moverEntreListas,
  parsearDuracion,
  porcentajeHoras,
  validarColumnas,
} from './tablero-agil.utils';

const tarjeta = (id: string, extra: Partial<Tarjeta> = {}): Tarjeta =>
  ({ id, estado: 'PENDIENTE', horas_estimadas: '10', horas_ejecutadas: '0', ...extra }) as Tarjeta;

describe('parsearDuracion', () => {
  it('entiende el formato de Jira', () => {
    expect(parsearDuracion('2h 30m')).toBe(2.5);
    expect(parsearDuracion('1d')).toBe(8);
    expect(parsearDuracion('1d 4h')).toBe(12);
    expect(parsearDuracion('90m')).toBe(1.5);
    expect(parsearDuracion('1.5h')).toBe(1.5);
  });

  it('un número solo son horas, con coma o punto', () => {
    expect(parsearDuracion('3')).toBe(3);
    expect(parsearDuracion('1,5')).toBe(1.5);
  });

  it('usa la jornada del tablero para los días', () => {
    expect(parsearDuracion('1d', 6)).toBe(6);
  });

  it('rechaza lo que no se entiende o no es positivo', () => {
    expect(parsearDuracion('')).toBeNull();
    expect(parsearDuracion('abc')).toBeNull();
    expect(parsearDuracion('2x')).toBeNull();
    expect(parsearDuracion('2h basura')).toBeNull();
    expect(parsearDuracion('0')).toBeNull();
    expect(parsearDuracion('0h')).toBeNull();
  });
});

describe('formatearDuracion', () => {
  it('escribe horas y minutos', () => {
    expect(formatearDuracion(2.5)).toBe('2h 30m');
    expect(formatearDuracion(3)).toBe('3h');
    expect(formatearDuracion(0.25)).toBe('15m');
    expect(formatearDuracion(0)).toBe('0h');
  });
});

describe('tarjeta', () => {
  it('calcula el porcentaje de horas y la superación de la estimación', () => {
    expect(porcentajeHoras(tarjeta('a', { horas_ejecutadas: '5' }))).toBe(50);
    expect(porcentajeHoras(tarjeta('a', { horas_ejecutadas: '20' }))).toBe(100);
    expect(porcentajeHoras(tarjeta('a', { horas_estimadas: '0' }))).toBe(0);
    expect(excedeEstimacion(tarjeta('a', { horas_ejecutadas: '12' }))).toBe(true);
    expect(excedeEstimacion(tarjeta('a', { horas_ejecutadas: '10' }))).toBe(false);
  });

  it('saca las iniciales del responsable', () => {
    expect(iniciales('Ana Pérez')).toBe('AP');
    expect(iniciales('Ana María Gómez Ruiz')).toBe('AR');
    expect(iniciales('Cher')).toBe('C');
    expect(iniciales(null)).toBe('—');
  });
});

describe('moverEnColumnas', () => {
  const columnas = [
    { id: 'c1', tarjetas: [tarjeta('t1'), tarjeta('t2')], total: 2 },
    { id: 'c2', tarjetas: [], total: 0 },
  ];

  it('pasa la tarjeta a la columna destino con su nuevo estado', () => {
    const resultado = moverEnColumnas(columnas, 't1', 'c2', 'EN_PROGRESO');
    expect(resultado[0].tarjetas.map((t) => t.id)).toEqual(['t2']);
    expect(resultado[0].total).toBe(1);
    expect(resultado[1].tarjetas.map((t) => t.id)).toEqual(['t1']);
    expect(resultado[1].tarjetas[0].estado).toBe('EN_PROGRESO');
    expect(resultado[1].total).toBe(1);
  });

  it('inserta en la posición indicada', () => {
    const con = [
      { id: 'c1', tarjetas: [tarjeta('t1')], total: 1 },
      { id: 'c2', tarjetas: [tarjeta('a'), tarjeta('b')], total: 2 },
    ];
    const resultado = moverEnColumnas(con, 't1', 'c2', 'EN_PROGRESO', 1);
    expect(resultado[1].tarjetas.map((t) => t.id)).toEqual(['a', 't1', 'b']);
  });

  it('no altera el original', () => {
    moverEnColumnas(columnas, 't1', 'c2', 'EN_PROGRESO');
    expect(columnas[0].tarjetas).toHaveLength(2);
  });

  it('si la tarjeta no existe, devuelve lo mismo', () => {
    expect(moverEnColumnas(columnas, 'x', 'c2', 'EN_PROGRESO')).toBe(columnas);
  });
});

describe('mensajeDeError', () => {
  it('toma detail, el primer error de un campo o el mensaje por defecto', () => {
    expect(mensajeDeError({ error: { detail: 'No permitido' } }, 'x')).toBe('No permitido');
    expect(mensajeDeError({ error: { horas: ['Debe ser positivo'] } }, 'x')).toBe('Debe ser positivo');
    expect(mensajeDeError({ error: 'Texto' }, 'x')).toBe('Texto');
    expect(mensajeDeError({}, 'x')).toBe('x');
    expect(mensajeDeError(null, 'x')).toBe('x');
  });
});

describe('moverEntreListas', () => {
  const listas = () => [
    { id: 's1', tareas: [tarjeta('a'), tarjeta('b')] },
    { id: 's2', tareas: [tarjeta('c')] },
    { id: null, tareas: [tarjeta('d')] },
  ];
  const ids = (ls: { tareas: { id: string }[] }[], i: number) => ls[i].tareas.map((t) => t.id);

  it('pasa la tarjeta de un sprint al backlog y a otra posición', () => {
    const r = moverEntreListas(listas(), 'a', null, 0);
    expect(ids(r, 0)).toEqual(['b']);
    expect(ids(r, 2)).toEqual(['a', 'd']);
  });

  it('sin posición va al final', () => {
    expect(ids(moverEntreListas(listas(), 'a', 's2'), 1)).toEqual(['c', 'a']);
  });

  it('reordena dentro de la misma lista', () => {
    expect(ids(moverEntreListas(listas(), 'a', 's1', 1), 0)).toEqual(['b', 'a']);
  });

  it('no altera el original y tolera tarjetas inexistentes', () => {
    const original = listas();
    moverEntreListas(original, 'a', null);
    expect(ids(original, 0)).toEqual(['a', 'b']);
    expect(moverEntreListas(original, 'x', null)).toBe(original);
  });
});

describe('diasRestantes', () => {
  it('cuenta los días hasta el fin y no baja de cero', () => {
    expect(diasRestantes('2026-03-10', '2026-03-04')).toBe(6);
    expect(diasRestantes('2026-03-04', '2026-03-04')).toBe(0);
    expect(diasRestantes('2026-03-01', '2026-03-04')).toBe(0);
    expect(diasRestantes(null, '2026-03-04')).toBeNull();
  });
});

describe('columnas del tablero', () => {
  const col = (clave: number, nombre: string, estado: ColumnaEdicion['estado'], limite_wip: number | null = null): ColumnaEdicion => ({
    clave,
    id: null,
    nombre,
    estado,
    limite_wip,
  });
  const validas = [col(1, 'Por hacer', 'PENDIENTE'), col(2, 'En curso', 'EN_PROGRESO', 3), col(3, 'Hecha', 'COMPLETADA')];

  it('acepta una configuración completa', () => {
    expect(validarColumnas(validas)).toBeNull();
  });

  it('exige columnas y nombres', () => {
    expect(validarColumnas([])).toContain('al menos una columna');
    expect(validarColumnas([...validas, col(4, '  ', 'BLOQUEADA')])).toContain('nombre');
  });

  it('rechaza nombres repetidos sin importar mayúsculas', () => {
    expect(validarColumnas([...validas, col(4, 'EN CURSO', 'EN_REVISION')])).toContain('repetirse');
  });

  it('exige pendiente, en progreso y completada', () => {
    const mensaje = validarColumnas([col(1, 'Por hacer', 'PENDIENTE'), col(2, 'Hecha', 'COMPLETADA')]);
    expect(mensaje).toContain('En progreso');
  });

  it('valida el límite de tareas en curso', () => {
    expect(validarColumnas([col(1, 'Por hacer', 'PENDIENTE', 0), ...validas.slice(1)])).toContain('límite');
    expect(validarColumnas([col(1, 'Por hacer', 'PENDIENTE', 1.5), ...validas.slice(1)])).toContain('límite');
  });

  it('mueve una columna sin mutar la lista y respeta los extremos', () => {
    const bajada = moverColumna(validas, 0, 1);
    expect(bajada.map((c) => c.clave)).toEqual([2, 1, 3]);
    expect(validas.map((c) => c.clave)).toEqual([1, 2, 3]);
    expect(moverColumna(validas, 0, -1)).toBe(validas);
    expect(moverColumna(validas, 2, 1)).toBe(validas);
  });
});

describe('formatoReloj', () => {
  it('escribe horas, minutos y segundos', () => {
    expect(formatoReloj(0)).toBe('0:00:00');
    expect(formatoReloj(7)).toBe('0:00:07');
    expect(formatoReloj(307)).toBe('0:05:07');
    expect(formatoReloj(5400)).toBe('1:30:00');
    expect(formatoReloj(36000 + 61)).toBe('10:01:01');
  });

  it('toma lo negativo o inválido como cero', () => {
    expect(formatoReloj(-5)).toBe('0:00:00');
    expect(formatoReloj(Number.NaN)).toBe('0:00:00');
  });

  it('el tiempo medido por el cronómetro vuelve a entenderse al precargar el formulario', () => {
    for (const horas of [0.02, 0.18, 1.5, 2.25, 24]) {
      expect(parsearDuracion(formatearDuracion(horas))).toBe(horas);
    }
  });
});
