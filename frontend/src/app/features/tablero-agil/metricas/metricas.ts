import { ChangeDetectionStrategy, Component, computed, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ChartOptions } from 'chart.js';

import { ETIQUETAS_ESTADO_TAREA } from '../../../core/models';
import { FechaCortaPipe } from '../../../shared/pipes';
import { Grafico } from '../../../shared/ui/grafico/grafico';
import { colorTema } from '../../../shared/ui/grafico/colores-tema';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { BurndownSprint, FlujoAcumulado, TiempoCiclo, Velocidad } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { TiempoTrabajadoPanel } from '../tiempo-trabajado/tiempo-trabajado';
import {
  ORDEN_FLUJO,
  alcanceCrecio,
  datosBurndown,
  datosFlujo,
  datosVelocidad,
  filasBurndown,
  filasFlujo,
  filasVelocidad,
  textoDias,
} from './metricas.utils';

type Carga = 'cargando' | 'listo' | 'error';

/** Métricas del tablero de un proyecto: burndown y velocidad (Scrum), flujo acumulado y tiempo
 * de ciclo. Todo se calcula en el servidor con lo que ya se guarda (fechas, tiempo y cambios de
 * estado), así que no hay datos anteriores a la puesta en marcha de esta función. */
@Component({
  selector: 'app-metricas-tablero',
  templateUrl: './metricas.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FechaCortaPipe, FormsModule, Grafico, Select, TiempoTrabajadoPanel],
})
export class MetricasTablero {
  private readonly servicio = inject(TableroAgilService);

  readonly proyectoId = input.required<string>();
  readonly esScrum = input(false);

  protected readonly opcionesVentana: OpcionSelect[] = [
    { valor: '14', etiqueta: 'Últimos 14 días' },
    { valor: '30', etiqueta: 'Últimos 30 días' },
    { valor: '60', etiqueta: 'Últimos 60 días' },
    { valor: '90', etiqueta: 'Últimos 90 días' },
  ];
  protected readonly ventana = signal('30');

  protected readonly velocidad = signal<Velocidad | null>(null);
  protected readonly burndown = signal<BurndownSprint | null>(null);
  protected readonly flujo = signal<FlujoAcumulado | null>(null);
  protected readonly ciclo = signal<TiempoCiclo | null>(null);
  protected readonly sprintElegido = signal<string | null>(null);

  protected readonly cargaVelocidad = signal<Carga>('cargando');
  protected readonly cargaBurndown = signal<Carga>('listo');
  protected readonly cargaFlujo = signal<Carga>('cargando');
  protected readonly cargaCiclo = signal<Carga>('cargando');

  protected readonly etiquetaEstado = ETIQUETAS_ESTADO_TAREA;
  protected readonly textoDias = textoDias;
  protected readonly columnasFlujo = ['Día', ...ORDEN_FLUJO.map((e) => ETIQUETAS_ESTADO_TAREA[e])];

  private readonly gris = () => colorTema('neutro-400');
  private readonly marcaClara = () => colorTema('primario-400');
  private readonly marcaOscura = () => colorTema('primario-800');

  protected readonly sprintsParaBurndown = computed<OpcionSelect[]>(() => {
    const v = this.velocidad();
    if (!v) return [];
    const filas = [...v.sprints].reverse();
    if (v.en_curso) filas.unshift(v.en_curso);
    return filas.map((f) => ({
      valor: f.id,
      etiqueta: f.estado === 'ACTIVO' ? `${f.nombre} (en curso)` : f.nombre,
    }));
  });

  protected readonly graficoBurndown = computed(() => {
    const b = this.burndown();
    return b ? datosBurndown(b, this.gris, this.marcaOscura) : null;
  });
  protected readonly filasBurndown = computed(() => {
    const b = this.burndown();
    return b ? filasBurndown(b) : [];
  });
  protected readonly alcanceCrecio = computed(() => {
    const b = this.burndown();
    return b ? alcanceCrecio(b) : false;
  });

  protected readonly graficoVelocidad = computed(() => {
    const v = this.velocidad();
    return v ? datosVelocidad(v, this.marcaClara, this.marcaOscura) : null;
  });
  protected readonly filasVelocidad = computed(() => {
    const v = this.velocidad();
    return v ? filasVelocidad(v) : [];
  });
  protected readonly hayVelocidad = computed(() => {
    const v = this.velocidad();
    return !!v && (v.sprints.length > 0 || !!v.en_curso);
  });

  protected readonly graficoFlujo = computed(() => {
    const f = this.flujo();
    return f ? datosFlujo(f) : null;
  });
  protected readonly filasFlujo = computed(() => {
    const f = this.flujo();
    return f ? filasFlujo(f) : [];
  });
  protected readonly hayFlujo = computed(() => (this.flujo()?.tareas ?? 0) > 0);

  protected readonly opcionesBurndown = this.opciones('Día del sprint', 'Horas que faltan', 'h', true, false);
  protected readonly opcionesVelocidad = this.opciones('Sprint', 'Horas', 'h', true, false);
  protected readonly opcionesFlujo = this.opciones('Día', 'Número de tareas', 'tarea(s)', true, true);

  constructor() {
    queueMicrotask(() => this.cargarTodo());
  }

  protected cambiarVentana(valor: string): void {
    this.ventana.set(valor);
    this.cargarFlujoYCiclo();
  }

  protected elegirSprint(id: string): void {
    this.sprintElegido.set(id);
    this.cargarBurndown(id);
  }

  protected recargar(): void {
    this.cargarTodo();
  }

  private cargarTodo(): void {
    if (this.esScrum()) this.cargarVelocidad();
    this.cargarFlujoYCiclo();
  }

  private cargarVelocidad(): void {
    this.cargaVelocidad.set('cargando');
    this.servicio.velocidad(this.proyectoId()).subscribe({
      next: (v) => {
        this.velocidad.set(v);
        this.cargaVelocidad.set('listo');
        const predeterminado = v.en_curso?.id ?? v.sprints[v.sprints.length - 1]?.id ?? null;
        const actual = this.sprintElegido();
        const vigente = actual && this.sprintsParaBurndown().some((o) => o.valor === actual);
        const id = vigente ? actual : predeterminado;
        this.sprintElegido.set(id);
        if (id) this.cargarBurndown(id);
        else this.burndown.set(null);
      },
      error: () => this.cargaVelocidad.set('error'),
    });
  }

  private cargarBurndown(id: string): void {
    this.cargaBurndown.set('cargando');
    this.servicio.burndown(id).subscribe({
      next: (b) => {
        this.burndown.set(b);
        this.cargaBurndown.set('listo');
      },
      error: () => this.cargaBurndown.set('error'),
    });
  }

  private cargarFlujoYCiclo(): void {
    const dias = Number(this.ventana());
    this.cargaFlujo.set('cargando');
    this.servicio.flujoAcumulado(this.proyectoId(), dias).subscribe({
      next: (f) => {
        this.flujo.set(f);
        this.cargaFlujo.set('listo');
      },
      error: () => this.cargaFlujo.set('error'),
    });
    this.cargaCiclo.set('cargando');
    this.servicio.tiempoCiclo(this.proyectoId(), dias).subscribe({
      next: (c) => {
        this.ciclo.set(c);
        this.cargaCiclo.set('listo');
      },
      error: () => this.cargaCiclo.set('error'),
    });
  }

  /** Opciones con títulos de ejes y leyenda, para que se lea qué se mide. */
  private opciones(ejeX: string, ejeY: string, unidad: string, leyenda: boolean, apilado: boolean): ChartOptions {
    return {
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: leyenda, position: 'top', align: 'end' },
        tooltip: {
          callbacks: {
            label: (ctx) => `${ctx.dataset.label ?? ''}: ${ctx.formattedValue} ${unidad}`,
          },
        },
      },
      scales: {
        x: { title: { display: true, text: ejeX }, ticks: { maxRotation: 0, autoSkip: true } },
        y: {
          beginAtZero: true,
          stacked: apilado,
          ticks: { precision: 0 },
          title: { display: true, text: ejeY },
        },
      },
    };
  }
}
