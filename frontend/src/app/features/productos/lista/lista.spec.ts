import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { environment } from '../../../../environments/environment';
import { ListaProductos } from './lista';

const URL = `${environment.apiBaseUrl}/productos/`;

interface Interno {
  cicloVida: { set(valor: string | null): void };
  busqueda: { set(valor: string): void };
  docIncompleta: { set(valor: boolean): void };
  aplicarFiltros(): void;
  limpiarFiltros(): void;
  abrirMigracion(): void;
  alternarSeleccion(id: string): void;
  crearProductos(): void;
  candidatos(): { id: string }[];
  seleccionados(): ReadonlySet<string>;
}

describe('ListaProductos', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(ListaProductos);
    pagina = fixture.componentInstance as unknown as Interno;
    http
      .expectOne((r) => r.url === URL)
      .flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('pide el listado con los filtros elegidos', () => {
    pagina.busqueda.set('portal');
    pagina.cicloVida.set('PRODUCCION');
    pagina.aplicarFiltros();

    const peticion = http.expectOne((r) => r.url === URL);
    expect(peticion.request.params.get('search')).toBe('portal');
    expect(peticion.request.params.get('ciclo_vida')).toBe('PRODUCCION');
    peticion.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('limpiar los filtros vuelve a pedir todo', () => {
    pagina.busqueda.set('x');
    pagina.limpiarFiltros();

    const peticion = http.expectOne((r) => r.url === URL);
    expect(peticion.request.params.has('search')).toBe(false);
    expect(peticion.request.params.has('ciclo_vida')).toBe(false);
    peticion.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('filtra por documentación incompleta', () => {
    pagina.docIncompleta.set(true);
    pagina.aplicarFiltros();

    const peticion = http.expectOne((r) => r.url === URL);
    expect(peticion.request.params.get('documentacion_incompleta')).toBe('true');
    peticion.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('propone los proyectos sin producto, con todos marcados, y crea los elegidos', () => {
    pagina.abrirMigracion();
    http
      .expectOne((r) => r.url === `${environment.apiBaseUrl}/productos/candidatos-desde-proyectos/`)
      .flush([
        { id: 'a', codigo: 'PRY-1', nombre: 'Portal', estado: 'PRODUCCION_SOPORTE', gerente_nombre: null },
        { id: 'b', codigo: 'PRY-2', nombre: 'Facturación', estado: 'PRODUCCION_SOPORTE', gerente_nombre: 'Ana' },
      ]);
    expect(pagina.candidatos().length).toBe(2);
    expect([...pagina.seleccionados()]).toEqual(['a', 'b']);

    pagina.alternarSeleccion('b');
    pagina.crearProductos();

    const creacion = http.expectOne(`${environment.apiBaseUrl}/productos/crear-desde-proyectos/`);
    expect(creacion.request.body).toEqual({ proyectos: ['a'] });
    creacion.flush({ creados: [{ proyecto: 'PRY-1', producto: 'PRD-0001' }], omitidos: [] });
    http
      .expectOne((r) => r.url === URL)
      .flush({ count: 0, next: null, previous: null, results: [] });
  });
});
