import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { environment } from '../../../../../environments/environment';
import { OperacionProducto } from './operacion';

const URL = environment.apiBaseUrl;
const VACIA = { count: 0, next: null, previous: null, results: [] };

interface Seccion {
  id: string;
  campos: { clave: string }[];
}

interface Interno {
  secciones: Seccion[];
  abrir(seccion: Seccion, fila?: Record<string, unknown>): void;
  cambiar(clave: string, valor: unknown): void;
  guardar(): void;
  errorDialogo(): string;
  filasDe(seccion: Seccion): Record<string, unknown>[];
  opcionesDe(campo: unknown): { valor: string; etiqueta: string }[];
}

describe('OperacionProducto', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(OperacionProducto);
    fixture.componentRef.setInput('productoId', 'p1');
    fixture.componentRef.setInput('puedeEditar', true);
    fixture.componentRef.setInput('clientes', [
      { cliente: 'c1', cliente_nombre: 'Acme' },
    ]);
    fixture.detectChanges();
    pagina = fixture.componentInstance as unknown as Interno;

    http.match((r) => r.url === `${URL}/usuarios/`).forEach((r) => r.flush(VACIA));
    for (const ruta of ['repositorios', 'versiones-producto', 'instalaciones', 'contactos-producto']) {
      const peticion = http.expectOne((r) => r.url === `${URL}/${ruta}/`);
      expect(peticion.request.params.get('producto')).toBe('p1');
      peticion.flush(
        ruta === 'repositorios'
          ? { ...VACIA, count: 1, results: [{ id: 'r1', nombre: 'api' }] }
          : VACIA,
      );
    }
  });

  const seccion = (id: string) => pagina.secciones.find((s) => s.id === id)!;

  it('carga las cuatro secciones del producto', () => {
    expect(pagina.secciones.map((s) => s.id)).toEqual([
      'repositorios',
      'versiones',
      'instalaciones',
      'contactos',
    ]);
    expect(pagina.filasDe(seccion('repositorios')).length).toBe(1);
    expect(pagina.filasDe(seccion('versiones')).length).toBe(0);
  });

  it('no deja guardar sin los campos obligatorios', () => {
    pagina.abrir(seccion('repositorios'));
    pagina.guardar();

    expect(pagina.errorDialogo()).toContain('Nombre');
    http.expectNone(`${URL}/repositorios/`);
  });

  it('crea un repositorio con el producto y recarga la sección', () => {
    pagina.abrir(seccion('repositorios'));
    pagina.cambiar('nombre', 'api-portal');
    pagina.cambiar('proveedor', 'GITHUB');
    pagina.cambiar('rol', 'BACKEND');
    pagina.cambiar('url', 'https://github.com/acme/api-portal');
    pagina.guardar();

    const peticion = http.expectOne((r) => r.method === 'POST' && r.url === `${URL}/repositorios/`);
    expect(peticion.request.body).toMatchObject({
      producto: 'p1',
      nombre: 'api-portal',
      url: 'https://github.com/acme/api-portal',
    });
    peticion.flush({});
    http.expectOne((r) => r.method === 'GET' && r.url === `${URL}/repositorios/`).flush(VACIA);
  });

  it('las instalaciones en infraestructura del cliente ofrecen los clientes del producto', () => {
    const campo = seccion('instalaciones').campos.find((c) => c.clave === 'cliente');

    expect(pagina.opcionesDe(campo)).toEqual([{ valor: 'c1', etiqueta: 'Acme' }]);
  });
});
