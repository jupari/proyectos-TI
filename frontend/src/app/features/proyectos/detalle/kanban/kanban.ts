import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { FormsModule } from '@angular/forms';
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
import { ToastService } from '../../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../../shared/pipes';
import { Badge } from '../../../../shared/ui/badge/badge';
import { Boton } from '../../../../shared/ui/boton/boton';
import { Modal } from '../../../../shared/ui/modal/modal';
import { Textarea } from '../../../../shared/ui/textarea/textarea';
import { TareaLista } from '../../../tareas/data/tareas.model';
import { TareasService } from '../../../tareas/data/tareas.service';
import { hoyIso } from '../linea-tiempo/linea-tiempo.utils';
import {
  ESTADOS_KANBAN,
  construirColumnas,
  construirColumnasPorEstado,
  tareaAtrasada,
} from './kanban.utils';

type Agrupacion = 'fase' | 'estado';

/** Tablero Kanban del proyecto. «Por fase»: una columna por fase (lectura).
 * «Por estado»: una columna por estado de tarea; al arrastrar una tarjeta a otra
 * columna (o usar «Mover a») se cambia su estado. */
@Component({
  selector: 'app-kanban-proyecto',
  templateUrl: './kanban.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Badge, Boton, FechaCortaPipe, FormsModule, Modal, NgTemplateOutlet, RouterLink, Textarea],
})
export class KanbanProyecto {
  private readonly tareasService = inject(TareasService);
  private readonly toast = inject(ToastService);

  readonly proyectoId = input.required<string>();
  readonly fases = input.required<FaseProyecto[]>();
  readonly hitos = input.required<Hito[]>();

  protected readonly ETIQUETAS_FASE = ETIQUETAS_ESTADO_FASE;
  protected readonly ETIQUETAS_TAREA = ETIQUETAS_ESTADO_TAREA;
  protected readonly ETIQUETAS_PRIORIDAD = ETIQUETAS_PRIORIDAD;
  protected readonly ESTADOS = ESTADOS_KANBAN;

  protected readonly hoy = hoyIso();
  protected readonly tareas = signal<TareaLista[]>([]);
  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly agrupacion = signal<Agrupacion>('fase');

  protected readonly arrastrada = signal<TareaLista | null>(null);
  protected readonly estadoDestino = signal<EstadoTarea | null>(null);
  protected readonly guardando = signal<string | null>(null);

  protected readonly tareaEnBloqueo = signal<TareaLista | null>(null);
  protected readonly notaBloqueo = signal('');

  protected readonly columnas = computed(() => construirColumnas(this.fases(), this.tareas(), this.hitos()));
  protected readonly columnasEstado = computed(() => construirColumnasPorEstado(this.tareas()));
  protected readonly totalTareas = computed(() => this.columnas().reduce((n, c) => n + c.tareas.length, 0));
  private readonly nombreFase = computed(() => new Map(this.fases().map((f) => [f.id, f.nombre])));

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

  protected faseDe(tarea: TareaLista): string {
    return (tarea.fase && this.nombreFase().get(tarea.fase)) || 'Sin fase';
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

  protected claseColumna(estado: EstadoTarea): string {
    const colores: Record<EstadoTarea, string> = {
      PENDIENTE: 'border-t-neutro-400',
      EN_PROGRESO: 'border-t-primario-500',
      EN_REVISION: 'border-t-primario-300',
      BLOQUEADA: 'border-t-peligro',
      COMPLETADA: 'border-t-exito',
      CANCELADA: 'border-t-neutro-300',
    };
    return colores[estado];
  }

  // --- Arrastrar y soltar (solo en la agrupación por estado) ---

  protected iniciarArrastre(evento: DragEvent, tarea: TareaLista): void {
    if (this.guardando()) {
      evento.preventDefault();
      return;
    }
    this.arrastrada.set(tarea);
    evento.dataTransfer?.setData('text/plain', tarea.id);
    if (evento.dataTransfer) evento.dataTransfer.effectAllowed = 'move';
  }

  protected terminarArrastre(): void {
    this.arrastrada.set(null);
    this.estadoDestino.set(null);
  }

  protected sobreColumna(evento: DragEvent, estado: EstadoTarea): void {
    if (!this.arrastrada()) return;
    evento.preventDefault();
    if (evento.dataTransfer) evento.dataTransfer.dropEffect = 'move';
    this.estadoDestino.set(estado);
  }

  protected soltarEn(evento: DragEvent, estado: EstadoTarea): void {
    evento.preventDefault();
    const tarea = this.arrastrada();
    this.terminarArrastre();
    if (tarea) this.moverTarea(tarea, estado);
  }

  protected alElegirMover(tarea: TareaLista, estado: string): void {
    this.moverTarea(tarea, estado as EstadoTarea);
  }

  private moverTarea(tarea: TareaLista, estado: EstadoTarea): void {
    if (estado === tarea.estado || this.guardando()) return;
    if (estado === 'BLOQUEADA') {
      this.tareaEnBloqueo.set(tarea);
      this.notaBloqueo.set('');
      return;
    }
    this.aplicarEstado(tarea, { estado });
  }

  protected confirmarBloqueo(): void {
    const tarea = this.tareaEnBloqueo();
    const nota = this.notaBloqueo().trim();
    if (!tarea) return;
    if (!nota) {
      this.toast.mostrar({ tipo: 'error', mensaje: 'Escriba el motivo del bloqueo.' });
      return;
    }
    this.tareaEnBloqueo.set(null);
    this.aplicarEstado(tarea, { estado: 'BLOQUEADA', nota });
  }

  protected cancelarBloqueo(): void {
    this.tareaEnBloqueo.set(null);
  }

  /** Cambia el estado en pantalla de inmediato y lo revierte si el servidor lo rechaza
   * (por ejemplo, completar una tarea con subtareas abiertas). */
  private aplicarEstado(tarea: TareaLista, datos: { estado: EstadoTarea; nota?: string }): void {
    const anterior = tarea;
    const actualizar = (cambios: Partial<TareaLista>) =>
      this.tareas.update((lista) => lista.map((t) => (t.id === tarea.id ? { ...t, ...cambios } : t)));

    actualizar({ estado: datos.estado });
    this.guardando.set(tarea.id);
    this.tareasService.cambiarEstado(tarea.id, datos).subscribe({
      next: (resultado) => {
        actualizar({ estado: resultado.estado, avance: resultado.avance });
        this.guardando.set(null);
        this.toast.mostrar({
          tipo: 'exito',
          mensaje: `${tarea.codigo} pasó a «${this.etiquetaTarea(datos.estado)}».`,
        });
      },
      error: (respuesta) => {
        actualizar({ estado: anterior.estado, avance: anterior.avance });
        this.guardando.set(null);
        const detalle = respuesta?.error?.estado?.[0] ?? respuesta?.error?.nota?.[0] ?? respuesta?.error?.detail;
        this.toast.mostrar({
          tipo: 'error',
          mensaje: typeof detalle === 'string' ? detalle : 'No se pudo cambiar el estado.',
        });
      },
    });
  }
}
