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
  aplicarFiltros(): void;
  limpiarFiltros(): void;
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
});
