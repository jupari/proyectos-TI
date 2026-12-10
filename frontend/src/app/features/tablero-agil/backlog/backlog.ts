import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { FormsModule } from '@angular/forms';

import { ETIQUETAS_ESTADO_TAREA, ETIQUETAS_PRIORIDAD, ETIQUETAS_TIPO_TAREA, EstadoTarea, Prioridad, TipoTarea } from '../../../core/models';
import { ConfirmacionService } from '../../../core/ui/confirmacion.service';
import { ToastService } from '../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../shared/pipes';
import { Badge } from '../../../shared/ui/badge/badge';
import { Boton } from '../../../shared/ui/boton/boton';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { Textarea } from '../../../shared/ui/textarea/textarea';
import { hoyIso } from '../../proyectos/detalle/linea-tiempo/linea-tiempo.utils';
import { SprintBacklog, Tarjeta } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { PanelTarea } from '../panel-tarea/panel-tarea';
import { RegistrarTiempo } from '../registrar-tiempo/registrar-tiempo';
import {
  ListaBacklog,
  diasRestantes,
  formatearDuracion,
  iniciales,
  mensajeDeError,
  moverEntreListas,
} from '../tablero-agil.utils';

/** Clave de la lista del backlog en el arrastre (los sprints usan su id). */
const BACKLOG = '__backlog__';

/** Planificación Scrum: los sprints sin cerrar y el backlog. Las tareas se arrastran entre las
 * listas (o con «Mover a»); el gestor crea, inicia y completa sprints. */
@Component({
  selector: 'app-backlog-tablero',
  templateUrl: './backlog.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    Badge,
    Boton,
    Datepicker,
    FechaCortaPipe,
    FormsModule,
    Input,
    Modal,
    NgTemplateOutlet,
    PanelTarea,
    RegistrarTiempo,
    Select,
    Textarea,
  ],
})
export class BacklogTablero {
  private readonly servicio = inject(TableroAgilService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);

  readonly proyectoId = input.required<string>();
  /** ADMIN, PMO o gerente del proyecto: el servidor lo vuelve a comprobar. */
  readonly puedeGestionar = input(false);

  protected readonly BACKLOG = BACKLOG;
  protected readonly hoy = hoyIso();
  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly sprints = signal<SprintBacklog[]>([]);
  protected readonly backlog = signal<Tarjeta[]>([]);
  protected readonly terminadasSinSprint = signal(0);
  protected readonly horasPorJornada = signal(8);

  protected readonly arrastrada = signal<Tarjeta | null>(null);
  protected readonly destino = signal<string | null>(null);
  protected readonly guardando = signal(false);

  protected readonly tareaPanel = signal<string | null>(null);
  protected readonly refrescoPanel = signal(0);
  protected readonly tarjetaTiempo = signal<Tarjeta | null>(null);

  // Formulario de sprint (crear / editar)
  protected readonly formAbierto = signal(false);
  protected readonly editandoId = signal<string | null>(null);
  protected readonly nombre = signal('');
  protected readonly inicio = signal<string | null>(null);
  protected readonly fin = signal<string | null>(null);
  protected readonly meta = signal('');
  protected readonly errorForm = signal('');
  protected readonly intento = signal(false);

  // Completar sprint
  protected readonly sprintACerrar = signal<SprintBacklog | null>(null);
  protected readonly destinoCierre = signal<string | null>(BACKLOG);

  protected readonly errorNombre = computed(() =>
    this.intento() && !this.nombre().trim() ? 'Escriba el nombre del sprint.' : '',
  );
  protected readonly opcionesDestinoCierre = computed<OpcionSelect[]>(() => {
    const actual = this.sprintACerrar();
    return [
      { valor: BACKLOG, etiqueta: 'Volver al backlog' },
      ...this.sprints()
        .filter((s) => s.id !== actual?.id && s.estado === 'FUTURO' && s.editable)
        .map((s) => ({ valor: s.id, etiqueta: `Pasar a «${s.nombre}»` })),
    ];
  });
  protected readonly pendientesAlCerrar = computed(() => {
    const s = this.sprintACerrar();
    return s ? s.tareas.filter((t) => t.estado !== 'COMPLETADA' && t.estado !== 'CANCELADA').length : 0;
  });
  protected readonly hayActivo = computed(() => this.sprints().some((s) => s.estado === 'ACTIVO'));

  constructor() {
    effect(() => {
      this.cargar(this.proyectoId());
    });
  }

  protected recargar(): void {
    this.cargar(this.proyectoId(), true);
  }

  private cargar(proyecto: string, silencioso = false): void {
    if (!silencioso) this.cargando.set(true);
    this.error.set(false);
    this.servicio.backlog(proyecto).subscribe({
      next: (datos) => {
        this.sprints.set(datos.sprints);
        this.backlog.set(datos.backlog);
        this.terminadasSinSprint.set(datos.terminadas_sin_sprint);
        this.horasPorJornada.set(Number(datos.tablero.horas_por_jornada));
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  // --- presentación ----------------------------------------------------------------------

  protected etiquetaEstado(estado: string): string {
    return ETIQUETAS_ESTADO_TAREA[estado as EstadoTarea] ?? estado;
  }
  protected etiquetaTipo(tipo: string): string {
    return ETIQUETAS_TIPO_TAREA[tipo as TipoTarea] ?? tipo;
  }
  protected etiquetaPrioridad(prioridad: string): string {
    return ETIQUETAS_PRIORIDAD[prioridad as Prioridad] ?? prioridad;
  }
  protected horas(valor: string | number): string {
    return formatearDuracion(Number(valor));
  }
  protected iniciales(nombre: string | null): string {
    return iniciales(nombre);
  }
  protected restantes(s: SprintBacklog): number | null {
    return s.estado === 'ACTIVO' ? diasRestantes(s.fecha_fin, this.hoy) : null;
  }
  protected porcentaje(s: SprintBacklog): number {
    return s.total ? Math.round((s.completadas / s.total) * 100) : 0;
  }
  protected puedeArrastrar(t: Tarjeta, sprint: SprintBacklog | null): boolean {
    return this.puedeGestionar() && !t.bloqueada_por_jira && (sprint === null || sprint.editable);
  }

  /** Destinos de «Mover a» para una tarea: el backlog y los sprints que se pueden modificar. */
  protected opcionesMover(sprintActual: string | null): OpcionSelect[] {
    const opciones: OpcionSelect[] = [];
    if (sprintActual !== null) opciones.push({ valor: BACKLOG, etiqueta: 'Backlog' });
    for (const s of this.sprints()) {
      if (s.editable && s.id !== sprintActual) opciones.push({ valor: s.id, etiqueta: s.nombre });
    }
    return opciones;
  }

  // --- arrastrar y soltar -------------------------------------------------------------------

  protected iniciarArrastre(evento: DragEvent, tarjeta: Tarjeta): void {
    if (this.guardando()) {
      evento.preventDefault();
      return;
    }
    this.arrastrada.set(tarjeta);
    evento.dataTransfer?.setData('text/plain', tarjeta.id);
    if (evento.dataTransfer) evento.dataTransfer.effectAllowed = 'move';
  }

  protected terminarArrastre(): void {
    this.arrastrada.set(null);
    this.destino.set(null);
  }

  protected sobreLista(evento: DragEvent, clave: string, aceptaSoltar: boolean): void {
    if (!this.arrastrada() || !aceptaSoltar) return;
    evento.preventDefault();
    this.destino.set(clave);
  }

  protected soltarEn(evento: DragEvent, clave: string, aceptaSoltar: boolean, posicion: number | null = null): void {
    evento.preventDefault();
    evento.stopPropagation();
    const tarjeta = this.arrastrada();
    this.terminarArrastre();
    if (tarjeta && aceptaSoltar) this.mover(tarjeta, clave, posicion);
  }

  protected moverA(tarjeta: Tarjeta, clave: string | null): void {
    if (clave) this.mover(tarjeta, clave, null);
  }

  private listas(): ListaBacklog[] {
    return [
      ...this.sprints().map((s) => ({ id: s.id as string | null, tareas: s.tareas })),
      { id: null, tareas: this.backlog() },
    ];
  }

  private aplicarListas(listas: ListaBacklog[]): void {
    this.sprints.update((ss) => ss.map((s) => ({ ...s, tareas: listas.find((l) => l.id === s.id)?.tareas ?? s.tareas })));
    this.backlog.set(listas.find((l) => l.id === null)?.tareas ?? []);
  }

  private mover(tarjeta: Tarjeta, clave: string, posicion: number | null): void {
    if (this.guardando()) return;
    const destinoId = clave === BACKLOG ? null : clave;
    const previas = this.listas();
    const origenId = previas.find((l) => l.tareas.some((t) => t.id === tarjeta.id))?.id;
    if (origenId === undefined) return;
    if (origenId === destinoId && posicion === null) return;

    const nuevas = moverEntreListas(previas, tarjeta.id, destinoId, posicion);
    const ordenDestino = nuevas.find((l) => l.id === destinoId)?.tareas.map((t) => t.id) ?? [];
    const antesSprints = this.sprints();
    const antesBacklog = this.backlog();
    this.aplicarListas(nuevas);
    this.guardando.set(true);

    const asignar = origenId === destinoId ? null : this.servicio.asignarASprint(this.proyectoId(), [tarjeta.id], destinoId);
    const reordenar = () => this.servicio.reordenar(this.proyectoId(), ordenDestino);
    const terminar = () => {
      this.guardando.set(false);
      this.recargar();
    };
    const fallar = (respuesta: unknown) => {
      this.guardando.set(false);
      this.sprints.set(antesSprints);
      this.backlog.set(antesBacklog);
      this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo mover la tarea.') });
    };

    if (asignar) {
      asignar.subscribe({ next: () => reordenar().subscribe({ next: terminar, error: terminar }), error: fallar });
    } else {
      reordenar().subscribe({ next: terminar, error: fallar });
    }
  }

  // --- sprints --------------------------------------------------------------------------------

  protected abrirCrear(): void {
    this.editandoId.set(null);
    this.nombre.set(`Sprint ${this.sprints().length + 1}`);
    this.inicio.set(null);
    this.fin.set(null);
    this.meta.set('');
    this.errorForm.set('');
    this.intento.set(false);
    this.formAbierto.set(true);
  }

  protected abrirEditar(s: SprintBacklog): void {
    this.editandoId.set(s.id);
    this.nombre.set(s.nombre);
    this.inicio.set(s.fecha_inicio);
    this.fin.set(s.fecha_fin);
    this.meta.set(s.meta);
    this.errorForm.set('');
    this.intento.set(false);
    this.formAbierto.set(true);
  }

  protected guardarSprint(): void {
    this.intento.set(true);
    if (!this.nombre().trim()) return;
    const cuerpo = {
      nombre: this.nombre().trim(),
      fecha_inicio: this.inicio() || null,
      fecha_fin: this.fin() || null,
      meta: this.meta().trim(),
    };
    const id = this.editandoId();
    const llamada = id ? this.servicio.editarSprint(id, cuerpo) : this.servicio.crearSprint(this.proyectoId(), cuerpo);
    this.guardando.set(true);
    llamada.subscribe({
      next: () => {
        this.guardando.set(false);
        this.formAbierto.set(false);
        this.toast.mostrar({ tipo: 'exito', mensaje: id ? 'Sprint actualizado.' : 'Sprint creado.' });
        this.recargar();
      },
      error: (respuesta) => {
        this.guardando.set(false);
        this.errorForm.set(mensajeDeError(respuesta, 'No se pudo guardar el sprint.'));
      },
    });
  }

  protected iniciar(s: SprintBacklog): void {
    this.guardando.set(true);
    this.servicio.iniciarSprint(s.id).subscribe({
      next: () => {
        this.guardando.set(false);
        this.toast.mostrar({ tipo: 'exito', mensaje: `«${s.nombre}» está en curso.` });
        this.recargar();
      },
      error: (respuesta) => {
        this.guardando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo iniciar el sprint.') });
      },
    });
  }

  protected abrirCierre(s: SprintBacklog): void {
    this.destinoCierre.set(BACKLOG);
    this.sprintACerrar.set(s);
  }

  protected confirmarCierre(): void {
    const s = this.sprintACerrar();
    if (!s) return;
    const destino = this.destinoCierre();
    this.guardando.set(true);
    this.servicio.cerrarSprint(s.id, destino && destino !== BACKLOG ? destino : null).subscribe({
      next: (r) => {
        this.guardando.set(false);
        this.sprintACerrar.set(null);
        this.toast.mostrar({
          tipo: 'exito',
          mensaje: `«${s.nombre}» cerrado: ${r.completadas} completada(s) y ${r.movidas} pendiente(s) ${
            r.destino ? `pasan a «${r.destino.nombre}»` : 'vuelven al backlog'
          }.`,
        });
        this.recargar();
      },
      error: (respuesta) => {
        this.guardando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo cerrar el sprint.') });
      },
    });
  }

  protected async eliminar(s: SprintBacklog): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Eliminar sprint',
      mensaje: `¿Eliminar «${s.nombre}»? Sus tareas vuelven al backlog.`,
      variante: 'peligro',
      textoConfirmar: 'Eliminar',
    });
    if (!confirmado) return;
    this.servicio.eliminarSprint(s.id).subscribe({
      next: () => this.recargar(),
      error: (respuesta) =>
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo eliminar el sprint.') }),
    });
  }

  // --- panel y tiempo ---------------------------------------------------------------------

  protected registrarDesdePanel(tareaId: string): void {
    const tarjeta = [...this.sprints().flatMap((s) => s.tareas), ...this.backlog()].find((t) => t.id === tareaId);
    if (tarjeta) this.tarjetaTiempo.set(tarjeta);
  }

  protected tiempoRegistrado(): void {
    this.tarjetaTiempo.set(null);
    this.refrescoPanel.update((n) => n + 1);
    this.recargar();
  }
}
