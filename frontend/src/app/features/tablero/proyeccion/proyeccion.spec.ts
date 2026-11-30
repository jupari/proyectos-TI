import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { environment } from '../../../../environments/environment';
import { ProyeccionRecursos } from '../../../core/models';
import { ProyeccionTablero } from './proyeccion';

const DATOS: ProyeccionRecursos = {
  ver: 'planeado',
  desde: '2026-03-02',
  semanas: [
    { inicio: '2026-03-02', fin: '2026-03-08' },
    { inicio: '2026-03-09', fin: '2026-03-15' },
  ],
  proyectos: [
    {
      id: 'p1',
      codigo: 'PRY-1',
      nombre: 'Portal',
      estado: 'EJECUCION',
      recursos: [{ id: 'r1', nombre: 'Ana', rol: 'Dev', horas: [14, 0], total: 14 }],
      horas: [14, 0],
      total: 14,
    },
  ],
  totales: { horas: [14, 0], total: 14 },
};

interface Interno {
  horas(valor: number): string;
  estaAbierto(id: string): boolean;
  alternar(id: string): void;
  cambiarSemanas(valor: string | null): void;
  etiquetasSemana(): string[];
}

describe('ProyeccionTablero', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(ProyeccionTablero);
    pagina = fixture.componentInstance as unknown as Interno;
  });

  it('pide la proyección con el horizonte y la lectura elegidos', () => {
    const inicial = http.expectOne((r) => r.url === `${environment.apiBaseUrl}/tablero/proyeccion/`);
    expect(inicial.request.params.get('semanas')).toBe('12');
    expect(inicial.request.params.get('ver')).toBe('planeado');
    inicial.flush(DATOS);

    pagina.cambiarSemanas('26');

    const nueva = http.expectOne((r) => r.url === `${environment.apiBaseUrl}/tablero/proyeccion/`);
    expect(nueva.request.params.get('semanas')).toBe('26');
    nueva.flush(DATOS);
    expect(pagina.etiquetasSemana().length).toBe(2);
  });

  it('deja vacías las celdas en cero y recoge o abre un proyecto', () => {
    http.expectOne((r) => r.url === `${environment.apiBaseUrl}/tablero/proyeccion/`).flush(DATOS);

    expect(pagina.horas(0)).toBe('');
    expect(pagina.horas(7.5)).toContain('7');
    expect(pagina.estaAbierto('p1')).toBe(true);
    pagina.alternar('p1');
    expect(pagina.estaAbierto('p1')).toBe(false);
  });
});
