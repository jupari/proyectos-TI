import { errorDeRango, etiquetaDia, mesEnCurso, porcentajeDe, ultimosDias } from './tiempo-trabajado.utils';

describe('tiempo-trabajado.utils', () => {
  it('calcula los últimos N días contando el actual', () => {
    expect(ultimosDias('2026-03-10', 7)).toEqual({ desde: '2026-03-04', hasta: '2026-03-10' });
    expect(ultimosDias('2026-03-03', 14)).toEqual({ desde: '2026-02-18', hasta: '2026-03-03' });
  });

  it('calcula el mes en curso', () => {
    expect(mesEnCurso('2026-03-17')).toEqual({ desde: '2026-03-01', hasta: '2026-03-17' });
  });

  it('escribe el día sin correrlo por la zona horaria', () => {
    expect(etiquetaDia('2026-03-02')).toContain('2 de marzo');
    expect(etiquetaDia('2026-03-02').toLowerCase()).toContain('lunes');
  });

  it('valida el rango', () => {
    expect(errorDeRango('', '2026-03-01')).not.toBeNull();
    expect(errorDeRango('2026-03-10', '2026-03-01')).not.toBeNull();
    expect(errorDeRango('2020-01-01', '2026-03-01')).toContain('366');
    expect(errorDeRango('2026-03-01', '2026-03-31')).toBeNull();
  });

  it('da un ancho de barra proporcional, con un mínimo visible', () => {
    expect(porcentajeDe(5, 10)).toBe(50);
    expect(porcentajeDe(0.1, 10)).toBe(2);
    expect(porcentajeDe(3, 0)).toBe(0);
  });
});
