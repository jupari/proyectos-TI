import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { environment } from '../../../../../environments/environment';
import { HistoriaHoras } from '../../../../core/models';
import { HistoriaHorasProducto } from './historia-horas';

const DATOS: HistoriaHoras = {
  producto: { id: 'p1', codigo: 'PRD-0001', nombre: 'Portal', fecha_produccion: '2026-03-01' },
  puede_ver_costos: false,
  resumen: {
    horas_planeadas: 100,
    horas_ejecutadas: 16,
    horas_construccion: 10,
    horas_posproduccion: 6,
    pct_horas: 16,
    costo_ejecutado: null,
    costo_construccion: null,
    primer_mes: '2026-01',
    ultimo_mes: '2026-03',
  },
  por_mes: [
    { mes: '2026-01', construccion: 10, posproduccion: 0, total: 10 },
    { mes: '2026-02', construccion: 0, posproduccion: 0, total: 0 },
    { mes: '2026-03', construccion: 0, posproduccion: 6, total: 6 },
  ],
  por_proyecto: [],
  por_recurso: [],
  por_perfil: [],
};

interface Interno {
  datos(): HistoriaHoras | null;
  hayHoras(): boolean;
  grafico(): { labels?: unknown[]; datasets: { label?: string; data: unknown[] }[] };
  numero(valor: number | null): string;
  porcentaje(valor: number | null): string;
}

describe('HistoriaHorasProducto', () => {
  let pagina: Interno;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(HistoriaHorasProducto);
    fixture.componentRef.setInput('productoId', 'p1');
    fixture.detectChanges();
    pagina = fixture.componentInstance as unknown as Interno;
  });

  it('pide la historia del producto y arma las dos series del gráfico', () => {
    http.expectOne(`${environment.apiBaseUrl}/productos/p1/historia-horas/`).flush(DATOS);

    expect(pagina.hayHoras()).toBe(true);
    const grafico = pagina.grafico();
    expect(grafico.labels?.length).toBe(3);
    expect(grafico.datasets.map((d) => d.label)).toEqual(['Construcción', 'Mantenimiento y soporte']);
    expect(grafico.datasets[0].data).toEqual([10, 0, 0]);
    expect(grafico.datasets[1].data).toEqual([0, 0, 6]);
  });

  it('sin horas no hay gráfico y los valores nulos se muestran con guion', () => {
    http
      .expectOne(`${environment.apiBaseUrl}/productos/p1/historia-horas/`)
      .flush({ ...DATOS, por_mes: [] });

    expect(pagina.hayHoras()).toBe(false);
    expect(pagina.porcentaje(null)).toBe('—');
    expect(pagina.numero(null)).toBe('—');
  });
});
