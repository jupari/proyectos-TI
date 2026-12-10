import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  untracked,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import {
  ETIQUETAS_ESTADO_TAREA,
  ETIQUETAS_PRIORIDAD,
  ETIQUETAS_TIPO_TAREA,
  EstadoTarea,
  Prioridad,
  TipoTarea,
} from '../../../core/models';
import { ConfirmacionService } from '../../../core/ui/confirmacion.service';
import { ToastService } from '../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../shared/pipes';
import { Badge } from '../../../shared/ui/badge/badge';
import { Boton } from '../../../shared/ui/boton/boton';
import { Drawer } from '../../../shared/ui/drawer/drawer';
import { Textarea } from '../../../shared/ui/textarea/textarea';
import { TareaDetalle } from '../../tareas/data/tareas.model';
import { TareasService } from '../../tareas/data/tareas.service';
import { ComentarioTarea, ItemActividad } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { formatearDuracion, formatoFechaHora, iniciales, mensajeDeError } from '../tablero-agil.utils';

type Pestana = 'comentarios' | 'actividad';

/** Panel lateral de una tarea (como el de Jira): datos, subtareas, comentarios y el hilo de
 * actividad, sin salir del tablero. */
@Component({
  selector: 'app-panel-tarea',
  templateUrl: './panel-tarea.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Badge, Boton, Drawer, FechaCortaPipe, FormsModule, RouterLink, Textarea],
})
export class PanelTarea {
  private readonly tareas = inject(TareasService);
  private readonly servicio = inject(TableroAgilService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);

  /** Tarea que se muestra; `null` mantiene el panel cerrado. */
  readonly tareaId = input<string | null>(null);
  /** Súbalo para que el panel vuelva a leer la tarea (p. ej. tras registrar tiempo). */
  readonly refrescar = input(0);
  readonly cerrar = output<void>();
  readonly registrarTiempo = output<string>();

  protected readonly detalle = signal<TareaDetalle | null>(null);
  protected readonly comentarios = signal<ComentarioTarea[]>([]);
  protected readonly actividad = signal<ItemActividad[] | null>(null);
  protected readonly pestana = signal<Pestana>('comentarios');
  protected readonly cargando = signal(false);
  protected readonly error = signal(false);

  protected readonly texto = signal('');
  protected readonly enviando = signal(false);
  protected readonly editando = signal<string | null>(null);
  protected readonly textoEdicion = signal('');

  protected readonly ETIQUETAS_ESTADO = ETIQUETAS_ESTADO_TAREA;
  protected readonly abierto = computed(() => this.tareaId() !== null);
  protected readonly titulo = computed(() => this.detalle()?.codigo ?? 'Tarea');

  constructor() {
    effect(() => {
      const id = this.tareaId();
      this.detalle.set(null);
      this.comentarios.set([]);
      this.actividad.set(null);
      this.pestana.set('comentarios');
      this.texto.set('');
      this.editando.set(null);
      this.error.set(false);
      if (id) this.cargar(id);
    });

    effect(() => {
      this.refrescar();
      untracked(() => {
        const id = this.tareaId();
        if (!id || !this.detalle()) return;
        this.tareas.obtenerDetalle(id).subscribe({
          next: (detalle) => {
            if (this.tareaId() === id) this.detalle.set(detalle);
          },
        });
        this.invalidarActividad();
      });
    });
  }

  private cargar(id: string): void {
    this.cargando.set(true);
    this.tareas.obtenerDetalle(id).subscribe({
      next: (detalle) => {
        if (this.tareaId() !== id) return;
        this.detalle.set(detalle);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
    this.servicio.comentarios(id).subscribe({
      next: (lista) => {
        if (this.tareaId() === id) this.comentarios.set(lista);
      },
    });
  }

  protected elegirPestana(pestana: Pestana): void {
    this.pestana.set(pestana);
    if (pestana === 'actividad' && this.actividad() === null) this.cargarActividad();
  }

  private cargarActividad(): void {
    const id = this.tareaId();
    if (!id) return;
    this.servicio.actividad(id).subscribe({
      next: (items) => {
        if (this.tareaId() === id) this.actividad.set(items);
      },
      error: () => this.actividad.set([]),
    });
  }

  /** Lo que cambia con un comentario nuevo, editado o borrado también cambia el hilo. */
  private invalidarActividad(): void {
    this.actividad.set(null);
    if (this.pestana() === 'actividad') this.cargarActividad();
  }

  protected comentar(): void {
    const id = this.tareaId();
    const texto = this.texto().trim();
    if (!id || !texto) return;
    this.enviando.set(true);
    this.servicio.crearComentario(id, texto).subscribe({
      next: (comentario) => {
        this.enviando.set(false);
        this.comentarios.update((lista) => [...lista, comentario]);
        this.texto.set('');
        this.invalidarActividad();
      },
      error: (respuesta) => {
        this.enviando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo publicar el comentario.') });
      },
    });
  }

  protected empezarEdicion(comentario: ComentarioTarea): void {
    this.editando.set(comentario.id);
    this.textoEdicion.set(comentario.texto);
  }

  protected guardarEdicion(comentario: ComentarioTarea): void {
    const id = this.tareaId();
    const texto = this.textoEdicion().trim();
    if (!id || !texto) return;
    this.servicio.editarComentario(id, comentario.id, texto).subscribe({
      next: (actualizado) => {
        this.comentarios.update((lista) => lista.map((c) => (c.id === actualizado.id ? actualizado : c)));
        this.editando.set(null);
        this.invalidarActividad();
      },
      error: (respuesta) =>
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo editar el comentario.') }),
    });
  }

  protected async eliminar(comentario: ComentarioTarea): Promise<void> {
    const id = this.tareaId();
    if (!id) return;
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Eliminar comentario',
      mensaje: '¿Eliminar este comentario?',
      variante: 'peligro',
      textoConfirmar: 'Eliminar',
    });
    if (!confirmado) return;
    this.servicio.eliminarComentario(id, comentario.id).subscribe({
      next: () => {
        this.comentarios.update((lista) => lista.filter((c) => c.id !== comentario.id));
        this.invalidarActividad();
      },
      error: (respuesta) =>
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo eliminar el comentario.') }),
    });
  }

  protected etiquetaEstado(estado: string | null | undefined): string {
    return estado ? (ETIQUETAS_ESTADO_TAREA[estado as EstadoTarea] ?? estado) : '—';
  }
  protected etiquetaTipo(tipo: string): string {
    return ETIQUETAS_TIPO_TAREA[tipo as TipoTarea] ?? tipo;
  }
  protected etiquetaPrioridad(prioridad: string): string {
    return ETIQUETAS_PRIORIDAD[prioridad as Prioridad] ?? prioridad;
  }
  protected horas(valor: string | number | null | undefined): string {
    return formatearDuracion(Number(valor ?? 0));
  }
  protected fechaHora(iso: string): string {
    return formatoFechaHora(iso);
  }
  protected iniciales(nombre: string | null): string {
    return iniciales(nombre);
  }
}
