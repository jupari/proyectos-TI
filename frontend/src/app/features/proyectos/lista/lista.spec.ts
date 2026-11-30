import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { environment } from '../../../../environments/environment';
import { ListaProyectos } from './lista';

function proyecto(id: string, estado: string): Record<string, unknown> {
  return {
    id,
    codigo: `P-${id}`,
    nombre: `Proyecto ${id}`,
    estado,
    prioridad: 'MEDIA',
    semaforo: 'VERDE',
    avance_reportado: '10',
    fecha_fin_plan: '2026-12-01',
    gerente_nombre: 'Ana',
    resumen_ejecucion: { pct_horas: null, pct_dinero: null, avance: '10' },
  };
}

interface Interno {
  columnasTablero(): { estado: string; proyectos: { id: string }[] }[];
  cambiarVista(vista: 'tabla' | 'tablero'): void;
  esTablero(): boolean;
}

describe('ListaProyectos: vista de tablero', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(ListaProyectos);
    pagina = fixture.componentInstance as unknown as Interno;
    // Catálogos de los filtros y la primera carga de la tabla.
    http
      .match((r) => /\/(areas|portafolios)\//.test(r.url))
      .forEach((r) => r.flush({ count: 0, next: null, previous: null, results: [] }));
    http
      .expectOne((r) => r.url === `${environment.apiBaseUrl}/proyectos/`)
      .flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('reparte los proyectos en columnas por estado y pide todos de una vez', () => {
    pagina.cambiarVista('tablero');

    const peticion = http.expectOne((r) => r.url === `${environment.apiBaseUrl}/proyectos/`);
    expect(peticion.request.params.get('page_size')).toBe('200');
    peticion.flush({
      count: 3,
      next: null,
      previous: null,
      results: [proyecto('1', 'EJECUCION'), proyecto('2', 'EJECUCION'), proyecto('3', 'CERRADO')],
    });

    expect(pagina.esTablero()).toBe(true);
    const columnas = pagina.columnasTablero();
    expect(columnas.map((c) => c.estado)).toEqual([
      'BORRADOR',
      'PLANEACION',
      'EJECUCION',
      'PRODUCCION_SOPORTE',
      'SUSPENDIDO',
      'CERRADO',
      'CANCELADO',
    ]);
    expect(columnas.find((c) => c.estado === 'EJECUCION')?.proyectos.map((p) => p.id)).toEqual([
      '1',
      '2',
    ]);
    expect(columnas.find((c) => c.estado === 'CERRADO')?.proyectos.length).toBe(1);
    expect(columnas.find((c) => c.estado === 'BORRADOR')?.proyectos.length).toBe(0);
  });
});
