import {
  ChangeDetectionStrategy,
  Component,
  OnInit,
  computed,
  inject,
  input,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { ChartData, ChartOptions } from 'chart.js';

import { HistoriaHoras } from '../../../../core/models';
import { ToastService } from '../../../../core/ui/toast.service';
import { MonedaPipe } from '../../../../shared/pipes';
import { Boton } from '../../../../shared/ui/boton/boton';
import { Card } from '../../../../shared/ui/card/card';
import { EstadoVacio } from '../../../../shared/ui/estado-vacio/estado-vacio';
import { FichaResumen } from '../../../../shared/ui/ficha-resumen/ficha-resumen';
import { colorTema } from '../../../../shared/ui/grafico/colores-tema';
import { Grafico } from '../../../../shared/ui/grafico/grafico';
import { ProductosService } from '../../data/productos.service';

const MESES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];

function etiquetaMes(mes: string): string {
  const [anio, numero] = mes.split('-');
  return `${MESES[Number(numero) - 1]} ${anio.slice(2)}`;
}

/** Historia de horas del producto: cuánto trabajo costó construirlo y mantenerlo, sumando las
 * horas aprobadas de todos sus proyectos. El dinero solo lo ve `ADMIN` y `PMO`. */
@Component({
  selector: 'app-historia-horas',
  templateUrl: './historia-horas.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, Boton, Card, EstadoVacio, FichaResumen, Grafico, MonedaPipe],
})
export class HistoriaHorasProducto implements OnInit {
  private readonly productosService = inject(ProductosService);
  private readonly toast = inject(ToastService);

  readonly productoId = input.required<string>();

  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly exportando = signal(false);
  protected readonly datos = signal<HistoriaHoras | null>(null);

  protected readonly hayHoras = computed(() => (this.datos()?.por_mes.length ?? 0) > 0);

  protected readonly grafico = computed<ChartData>(() => {
    const meses = this.datos()?.por_mes ?? [];
    return {
      labels: meses.map((m) => etiquetaMes(m.mes)),
      datasets: [
        {
          label: 'Construcción',
          data: meses.map((m) => m.construccion),
          backgroundColor: colorTema('primario-500'),
          stack: 'horas',
        },
        {
          label: 'Mantenimiento y soporte',
          data: meses.map((m) => m.posproduccion),
          backgroundColor: colorTema('neutro-400'),
          stack: 'horas',
        },
      ],
    };
  });

  protected readonly opcionesGrafico: ChartOptions = {
    scales: {
      x: { stacked: true },
      y: { stacked: true, beginAtZero: true, title: { display: true, text: 'Horas' } },
    },
  };

  protected readonly filasTabla = computed(() =>
    (this.datos()?.por_mes ?? []).map((m) => [etiquetaMes(m.mes), m.construccion, m.posproduccion]),
  );

  ngOnInit(): void {
    this.cargar();
  }

  private cargar(): void {
    this.productosService.historiaHoras(this.productoId()).subscribe({
      next: (datos) => {
        this.datos.set(datos);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected exportar(): void {
    this.exportando.set(true);
    this.productosService.exportarHistoriaHoras(this.productoId()).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const enlace = document.createElement('a');
        enlace.href = url;
        enlace.download = `historia-horas-${this.datos()?.producto.codigo ?? 'producto'}.xlsx`;
        enlace.click();
        URL.revokeObjectURL(url);
        this.exportando.set(false);
      },
      error: () => {
        this.exportando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo generar el Excel.' });
      },
    });
  }

  protected numero(valor: number | null): string {
    return valor === null
      ? '—'
      : valor.toLocaleString('es-CO', { minimumFractionDigits: 0, maximumFractionDigits: 1 });
  }

  protected porcentaje(valor: number | null): string {
    return valor === null ? '—' : `${this.numero(valor)} %`;
  }

  protected nombreMes(mes: string | null): string {
    return mes ? etiquetaMes(mes) : '—';
  }
}
