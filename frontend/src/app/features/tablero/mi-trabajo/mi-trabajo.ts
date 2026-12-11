import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  linkedSignal,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { ETIQUETAS_ESTADO_TAREA, EstadoTarea, MiTrabajo } from '../../../core/models';
import { FechaCortaPipe, HorasPipe } from '../../../shared/pipes';
import { EstadoVacio } from '../../../shared/ui/estado-vacio/estado-vacio';
import { FichaResumen } from '../../../shared/ui/ficha-resumen/ficha-resumen';
import { Boton } from '../../../shared/ui/boton/boton';
import { Progreso } from '../../../shared/ui/progreso/progreso';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { ToastService } from '../../../core/ui/toast.service';
import { TableroService } from '../data/tablero.service';

const FILAS_POR_PAGINA = 10;

/** «Mi trabajo»: las tareas abiertas del recurso ligado al usuario. Es de solo
 * lectura: el equipo actualiza sus tareas en Jira y aquí se consultan, con las
 * del sprint activo primero. */
@Component({
  selector: 'app-mi-trabajo',
  templateUrl: './mi-trabajo.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    RouterLink,
    Boton,
    EstadoVacio,
    FichaResumen,
    Progreso,
    Select,
    FechaCortaPipe,
    HorasPipe,
  ],
})
export class MiTrabajoPagina {
  private readonly tableroService = inject(TableroService);
  private readonly toast = inject(ToastService);

  protected readonly exportando = signal(false);

  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly datos = signal<MiTrabajo | null>(null);
  /** Filtros combinables; `null` es «todos». */
  protected readonly proyecto = signal<string | null>(null);
  /** Solo administrador: un id de recurso o `'sin-asignar'`. */
  protected readonly responsable = signal<string | null>(null);
  protected readonly estado = signal<string | null>(null);

  protected readonly opcionesProyecto = computed<OpcionSelect[]>(() => {
    const porId = new Map<string, string>();
    for (const t of this.datos()?.tareas ?? []) {
      porId.set(t.proyecto_id, `${t.proyecto_codigo} — ${t.proyecto_nombre}`);
    }
    return [...porId.entries()]
      .map(([valor, etiqueta]) => ({ valor, etiqueta }))
      .sort((a, b) => a.etiqueta.localeCompare(b.etiqueta, 'es'));
  });

  /** Solo los estados que de verdad tienen tareas, en el orden del ciclo de vida. */
  protected readonly opcionesEstado = computed<OpcionSelect[]>(() => {
    const presentes = new Set((this.datos()?.tareas ?? []).map((t) => t.estado));
    return (Object.keys(ETIQUETAS_ESTADO_TAREA) as EstadoTarea[])
      .filter((estado) => presentes.has(estado))
      .map((estado) => ({ valor: estado, etiqueta: ETIQUETAS_ESTADO_TAREA[estado] }));
  });

  protected readonly hayFiltros = computed(
    () => !!(this.proyecto() || this.responsable() || this.estado()),
  );

  protected readonly opcionesResponsable = computed<OpcionSelect[]>(() =>
    (this.datos()?.responsables ?? []).map((r) => ({
      valor: r.id ?? 'sin-asignar',
      etiqueta: `${r.nombre} (${r.total})`,
    })),
  );

  protected readonly tareas = computed(() => {
    const proyecto = this.proyecto();
    const responsable = this.responsable();
    const estado = this.estado();
    return (this.datos()?.tareas ?? []).filter(
      (t) =>
        (!proyecto || t.proyecto_id === proyecto) &&
        (!responsable || (t.responsable_id ?? 'sin-asignar') === responsable) &&
        (!estado || t.estado === estado),
    );
  });

  /** Página pedida; vuelve a la 1 cuando cambia cualquier filtro. */
  protected readonly pagina = linkedSignal({
    source: () => [this.proyecto(), this.responsable(), this.estado()],
    computation: () => 1,
  });
  protected readonly totalPaginas = computed(() =>
    Math.max(1, Math.ceil(this.tareas().length / FILAS_POR_PAGINA)),
  );
  protected readonly paginaEfectiva = computed(() => Math.min(this.pagina(), this.totalPaginas()));
  protected readonly tareasPagina = computed(() => {
    const inicio = (this.paginaEfectiva() - 1) * FILAS_POR_PAGINA;
    return this.tareas().slice(inicio, inicio + FILAS_POR_PAGINA);
  });

  /** Se recalcula con el filtro para que las fichas siempre cuadren con la tabla. */
  protected readonly resumen = computed(() => {
    const filas = this.tareas();
    return {
      total: filas.length,
      vencidas: filas.filter((t) => t.vencida).length,
      bloqueadas: filas.filter((t) => t.estado === 'BLOQUEADA').length,
      horasPendientes: filas.reduce(
        (suma, t) => suma + Math.max(t.horas_estimadas - t.horas_jira, 0),
        0,
      ),
    };
  });

  constructor() {
    this.tableroService.miTrabajo().subscribe({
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

  /** Baja un Excel con lo filtrado; incluye las tareas terminadas para sumar todas las horas. */
  protected exportar(): void {
    this.exportando.set(true);
    this.tableroService
      .exportarMiTrabajo({
        proyecto: this.proyecto(),
        responsable: this.responsable(),
        estado: this.estado(),
      })
      .subscribe({
        next: (blob) => {
          const url = URL.createObjectURL(blob);
          const enlace = document.createElement('a');
          enlace.href = url;
          enlace.download = 'horas-por-tarea.xlsx';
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

  protected irAPagina(numero: number): void {
    this.pagina.set(Math.min(Math.max(1, numero), this.totalPaginas()));
  }

  protected limpiarFiltros(): void {
    this.proyecto.set(null);
    this.responsable.set(null);
    this.estado.set(null);
  }

  protected etiquetaEstado(estado: string): string {
    return ETIQUETAS_ESTADO_TAREA[estado as EstadoTarea] ?? estado;
  }
}
