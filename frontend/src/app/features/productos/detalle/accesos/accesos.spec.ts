import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { environment } from '../../../../../environments/environment';
import { AccesosProducto } from './accesos';

const URL = environment.apiBaseUrl;
const VACIA = { count: 0, next: null, previous: null, results: [] };

interface Interno {
  abrir(acceso?: unknown): void;
  guardar(): void;
  errorDialogo(): string;
  instalacion: { set(valor: string | null): void };
  usuario: { set(valor: string): void };
  dondeVive: { set(valor: string): void };
  conAlertas(): number;
  accesos(): { alertas: string[] }[];
}

describe('AccesosProducto', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(AccesosProducto);
    fixture.componentRef.setInput('productoId', 'p1');
    fixture.componentRef.setInput('puedeEditar', true);
    fixture.detectChanges();
    pagina = fixture.componentInstance as unknown as Interno;

    http.match((r) => r.url === `${URL}/usuarios/`).forEach((r) => r.flush(VACIA));
    http.expectOne((r) => r.url === `${URL}/instalaciones/`).flush({
      ...VACIA,
      results: [{ id: 'i1', ambiente_etiqueta: 'Producción', alojamiento_etiqueta: 'Nube' }],
    });
    const accesos = http.expectOne((r) => r.url === `${URL}/accesos/`);
    expect(accesos.request.params.get('producto')).toBe('p1');
    accesos.flush({
      ...VACIA,
      count: 2,
      results: [
        { id: 'a1', alertas: ['vencido', 'sin_responsable'] },
        { id: 'a2', alertas: [] },
      ],
    });
  });

  it('cuenta los accesos que necesitan atención', () => {
    expect(pagina.accesos().length).toBe(2);
    expect(pagina.conAlertas()).toBe(1);
  });

  it('exige el usuario y dónde vive la clave, y nunca manda una clave', () => {
    pagina.abrir();
    pagina.guardar();
    expect(pagina.errorDialogo()).toContain('usuario');
    http.expectNone(`${URL}/accesos/`);

    pagina.usuario.set('svc_portal');
    pagina.dondeVive.set('Bitwarden · Portal PROD');
    pagina.guardar();

    const peticion = http.expectOne((r) => r.method === 'POST' && r.url === `${URL}/accesos/`);
    const cuerpo = peticion.request.body as Record<string, unknown>;
    expect(cuerpo['donde_vive_la_clave']).toBe('Bitwarden · Portal PROD');
    expect(cuerpo['instalacion']).toBe('i1');
    expect(Object.keys(cuerpo).filter((k) => /clave$|password|secreto|token/i.test(k))).toEqual([
      'donde_vive_la_clave',
    ]);
    peticion.flush({});
    http.expectOne((r) => r.method === 'GET' && r.url === `${URL}/accesos/`).flush(VACIA);
  });
});
