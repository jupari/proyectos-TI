import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import {
  ETIQUETAS_ESTADO_FASE,
  ETIQUETAS_ESTADO_TAREA,
  ETIQUETAS_PRIORIDAD,
  EstadoFase,
  EstadoTarea,
  FaseProyecto,
  Hito,
  Prioridad,
} from '../../../../core/models';
import { FechaCortaPipe } from '../../../../shared/pipes';
import { Badge } from '../../../../shared/ui/badge/badge';
import { TareaLista } from '../../../tareas/data/tareas.model';
import { TareasService } from '../../../tareas/data/tareas.service';
import { hoyIso } from '../linea-tiempo/linea-tiempo.utils';
import { construirColumnas, tareaAtrasada } from './kanban.utils';

/** Tablero Kanban del proyecto: una columna por fase con sus tareas y las
 * fechas de cada una. Es de lectura: para editar, la tarjeta lleva a la tarea. */
@Component({
  selector: 'app-kanban-proyecto',
  templateUrl: './kanban.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Badge, FechaCortaPipe, RouterLink],
})
export class KanbanProyecto {
  private readonly tareasService = inject(TareasService);

  readonly proyectoId = input.required<string>();
  readonly fases = input.required<FaseProyecto[]>();
  readonly hitos = input.required<Hito[]>();

  protected readonly ETIQUETAS_FASE = ETIQUETAS_ESTADO_FASE;
  protected readonly ETIQUETAS_TAREA = ETIQUETAS_ESTADO_TAREA;
  protected readonly ETIQUETAS_PRIORIDAD = ETIQUETAS_PRIORIDAD;

  protected readonly hoy = hoyIso();
  protected readonly tareas = signal<TareaLista[]>([]);
  protected readonly cargando = signal(true);
  protected readonly error = signal(false);

  protected readonly columnas = computed(() => construirColumnas(this.fases(), this.tareas(), this.hitos()));
  protected readonly totalTareas = computed(() => this.columnas().reduce((n, c) => n + c.tareas.length, 0));

  constructor() {
    effect(() => {
      const proyecto = this.proyectoId();
      this.cargando.set(true);
      this.error.set(false);
      this.tareasService.listarTareas({ proyecto, page_size: 200 }).subscribe({
        next: (respuesta) => {
          this.tareas.set(respuesta.results);
          this.cargando.set(false);
        },
        error: () => {
          this.error.set(true);
          this.cargando.set(false);
        },
      });
    });
  }

  protected atrasada(tarea: TareaLista): boolean {
    return tareaAtrasada(tarea, this.hoy);
  }

  protected etiquetaTarea(estado: string): string {
    return ETIQUETAS_ESTADO_TAREA[estado as EstadoTarea] ?? estado;
  }

  protected etiquetaPrioridad(prioridad: string): string {
    return ETIQUETAS_PRIORIDAD[prioridad as Prioridad] ?? prioridad;
  }

  protected etiquetaFase(estado: EstadoFase): string {
    return ETIQUETAS_ESTADO_FASE[estado];
  }

  protected avance(tarea: TareaLista): number {
    return Math.max(0, Math.min(100, Math.round(Number(tarea.avance) || 0)));
  }

  protected claseBorde(tarea: TareaLista): string {
    if (tarea.estado === 'COMPLETADA') return 'border-l-exito';
    if (this.atrasada(tarea) || tarea.estado === 'BLOQUEADA') return 'border-l-peligro';
    if (tarea.estado === 'EN_PROGRESO' || tarea.estado === 'EN_REVISION') return 'border-l-primario-500';
    return 'border-l-neutro-300';
  }
}
