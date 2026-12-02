import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { environment } from '../../../../../environments/environment';
import { Documentacion, TipoDocumentacion } from '../../../../core/models';
import { DocumentacionProducto } from './documentacion';

const TIPO: TipoDocumentacion = {
  tipo: 'MANUAL_TECNICO',
  etiqueta: 'Manual técnico',
  nivel: 'obligatorio',
  tiene_plantilla: true,
  cumplido: false,
  documentos: [],
};

const DATOS: Documentacion = {
  tipos: [TIPO],
  completitud: {
    obligatorios_total: 5,
    obligatorios_cumplidos: 0,
    porcentaje: 0,
    faltantes: ['Manual técnico'],
    desactualizados: 0,
  },
};

interface Interno {
  datos(): Documentacion | null;
  abrirDialogo(tipo: TipoDocumentacion): void;
  guardar(): void;
  titulo: { set(valor: string): void };
  modo: { set(valor: 'archivo' | 'enlace'): void };
  enlace: { set(valor: string): void };
  errorDialogo(): string;
  dialogoAbierto(): boolean;
}

describe('DocumentacionProducto', () => {
  let pagina: Interno;
  let http: HttpTestingController;
  const URL_DOCUMENTACION = `${environment.apiBaseUrl}/productos/p1/documentacion/`;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(DocumentacionProducto);
    fixture.componentRef.setInput('productoId', 'p1');
    fixture.componentRef.setInput('puedeEditar', true);
    fixture.detectChanges();
    pagina = fixture.componentInstance as unknown as Interno;
    http.expectOne(URL_DOCUMENTACION).flush(DATOS);
  });

  it('carga la lista de verificación del producto', () => {
    expect(pagina.datos()?.completitud.obligatorios_total).toBe(5);
    expect(pagina.datos()?.tipos[0].etiqueta).toBe('Manual técnico');
  });

  it('no guarda un documento sin enlace ni archivo', () => {
    pagina.abrirDialogo(TIPO);
    pagina.modo.set('enlace');
    pagina.enlace.set('   ');
    pagina.guardar();

    expect(pagina.errorDialogo()).toContain('enlace');
    http.expectNone(`${environment.apiBaseUrl}/documentos-producto/`);
  });

  it('guarda el enlace como formulario y recarga la lista', () => {
    pagina.abrirDialogo(TIPO);
    pagina.enlace.set('https://wiki.example/manual');
    pagina.guardar();

    const peticion = http.expectOne(`${environment.apiBaseUrl}/documentos-producto/`);
    const cuerpo = peticion.request.body as FormData;
    expect(cuerpo.get('producto')).toBe('p1');
    expect(cuerpo.get('tipo')).toBe('MANUAL_TECNICO');
    expect(cuerpo.get('enlace')).toBe('https://wiki.example/manual');
    peticion.flush({});

    expect(pagina.dialogoAbierto()).toBe(false);
    http.expectOne(URL_DOCUMENTACION).flush(DATOS);
  });
});
