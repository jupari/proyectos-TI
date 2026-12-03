import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { environment } from '../../../../environments/environment';
import { ClientesProductos } from './clientes';

const URL = environment.apiBaseUrl;
const VACIA = { count: 0, next: null, previous: null, results: [] };

interface Interno {
  clientes(): { id: string; nombre: string }[];
  abrirCliente(cliente?: unknown): void;
  guardarCliente(): void;
  nombre: { set(valor: string): void };
  errorDialogo(): string;
  abrirProducto(cliente: unknown): void;
  alElegirProducto(id: string | null): void;
  alias: { set(valor: string): void };
  guardarProducto(): void;
  opcionesProducto(): { valor: string; etiqueta: string }[];
}

const ACME = {
  id: 'c1',
  nombre: 'Acme',
  productos: [{ id: 'a1', producto: 'p1', producto_codigo: 'PRD-0001', producto_nombre: 'Portal', alias: 'Portal Acme', estado: 'ACTIVO' }],
};

describe('ClientesProductos', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(ClientesProductos);
    pagina = fixture.componentInstance as unknown as Interno;
    http.expectOne((r) => r.url === `${URL}/clientes/`).flush({ ...VACIA, count: 1, results: [ACME] });
  });

  it('lista los clientes con sus productos y alias', () => {
    expect(pagina.clientes().map((c) => c.nombre)).toEqual(['Acme']);
  });

  it('no crea un cliente sin nombre y lo crea con los datos escritos', () => {
    pagina.abrirCliente();
    pagina.guardarCliente();
    expect(pagina.errorDialogo()).toContain('nombre');
    http.expectNone(`${URL}/clientes/`);

    pagina.nombre.set('Zeta');
    pagina.guardarCliente();
    const peticion = http.expectOne((r) => r.method === 'POST' && r.url === `${URL}/clientes/`);
    expect(peticion.request.body).toMatchObject({ nombre: 'Zeta' });
    peticion.flush({});
    http.expectOne((r) => r.method === 'GET' && r.url === `${URL}/clientes/`).flush(VACIA);
  });

  it('asigna un producto con su alias y no ofrece el que el cliente ya usa', () => {
    pagina.abrirProducto(ACME);
    http.expectOne((r) => r.url === `${URL}/productos/`).flush({
      ...VACIA,
      results: [
        { id: 'p1', codigo: 'PRD-0001', nombre: 'Portal', version_actual: '1.0' },
        { id: 'p2', codigo: 'PRD-0002', nombre: 'Facturación', version_actual: '2.1' },
      ],
    });
    expect(pagina.opcionesProducto().map((o) => o.valor)).toEqual(['p2']);

    pagina.alElegirProducto('p2');
    pagina.alias.set('Facturación Acme');
    pagina.guardarProducto();

    const peticion = http.expectOne((r) => r.method === 'POST' && r.url === `${URL}/clientes-producto/`);
    expect(peticion.request.body).toMatchObject({
      producto: 'p2',
      cliente: 'c1',
      alias: 'Facturación Acme',
      version_entregada: '2.1',
    });
    peticion.flush({});
    http.expectOne((r) => r.method === 'GET' && r.url === `${URL}/clientes/`).flush(VACIA);
  });
});
