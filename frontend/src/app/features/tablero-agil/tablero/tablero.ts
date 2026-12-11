import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import {
  ETIQUETAS_PRIORIDAD,
  ETIQUETAS_TIPO_TAREA,
  EstadoTarea,
  Prioridad,
  TipoTarea,
} from '../../../core/models';
import { ConfirmacionService } from '../../../core/ui/confirmacion.service';
import { ToastService } from '../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../shared/pipes';
import { Boton } from '../../../shared/ui/boton/boton';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { Textarea } from '../../../shared/ui/textarea/textarea';
import { hoyIso } from '../../proyectos/detalle/linea-tiempo/linea-tiempo.utils';
import { ColumnaTarjetas, ConfiguracionTablero, Tarjeta, TiempoMedido } from '../data/tablero-agil.model';
import { CronometroService } from '../data/cronometro.service';
import { TableroAgilService } from '../data/tablero-agil.service';
import { NuevaActividad } from '../nueva-actividad/nueva-actividad';
import { PanelTarea } from '../panel-tarea/panel-tarea';
import { RegistrarTiempo } from '../registrar-tiempo/registrar-tiempo';
import {
  diasRestantes,
  excedeEstimacion,
  formatearDuracion,
  formatoReloj,
  iniciales,
  mensajeDeError,
  moverEnColumnas,
  porcentajeHoras,
} from '../tablero-agil.utils';

const COLOR_COLUMNA: Record<EstadoTarea, string> = {
  PENDIENTE: 'border-t-neutro-400',
  EN_PROGRESO: 'border-t-primario-500',
  EN_REVISION: 'border-t-primario-300',
  BLOQUEADA: 'border-t-peligro',
  COMPLETADA: 'border-t-exito',
  CANCELADA: 'border-t-neutro-300',
};

/** Tablero de trabajo del equipo (Kanban por columnas configurables del proyecto): las tarjetas se
 * arrastran entre columnas (o con «Mover a»), se crean actividades y se registra tiempo. */
@Component({
  selector: 'app-tablero-agil',
  templateUrl: './tablero.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    Boton,
    FechaCortaPipe,
    FormsModule,
    Input,
    Modal,
    NuevaActividad,
    PanelTarea,
    RegistrarTiempo,
    RouterLink,
    Select,
    Textarea,
  ],
})
export class TableroAgil {
  private readonly servicio = inject(TableroAgilService);
  private readonly toast = inject(ToastService);
  protected readonly cronometro = inject(CronometroService);
  private readonly confirmacion = inject(ConfirmacionService);

  readonly proyectoId = input.required<string>();
  /** Si es verdadero el tablero abre mostrando solo las tareas del usuario. */
  readonly soloMiasInicial = input(false);

  protected readonly hoy = hoyIso();
  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly columnas = signal<ColumnaTarjetas[]>([]);
  protected readonly sinColumna = signal<Tarjeta[]>([]);
  protected readonly config = signal<ConfiguracionTablero | null>(null);
  protected readonly miRecurso = signal<string | null>(null);

  protected readonly soloMias = signal(false);
  protected readonly texto = signal('');
  protected readonly responsable = signal<string | null>(null);
  protected readonly tipo = signal<string | null>(null);
  protected readonly epica = signal<string | null>(null);

  protected readonly arrastrada = signal<Tarjeta | null>(null);
  protected readonly columnaDestino = signal<string | null>(null);
  protected readonly guardando = signal<string | null>(null);

  protected readonly tarjetaTiempo = signal<Tarjeta | null>(null);
  /** Si el tiempo viene del cronómetro, lo medido; el formulario se precarga con eso. */
  protected readonly tiempoMedido = signal<TiempoMedido | null>(null);
  protected readonly cronometroOcupado = signal(false);
  protected readonly tareaPanel = signal<string | null>(null);
  protected readonly refrescoPanel = signal(0);
  protected readonly nuevaAbierta = signal(false);
  protected readonly bloqueo = signal<{ tarjeta: Tarjeta; columna: ColumnaTarjetas } | null>(null);
  protected readonly notaBloqueo = signal('');

  protected readonly ETIQUETAS_TIPO = ETIQUETAS_TIPO_TAREA;
  protected readonly ETIQUETAS_PRIORIDAD = ETIQUETAS_PRIORIDAD;

  protected readonly horasPorJornada = computed(() => Number(this.config()?.horas_por_jornada ?? 8));
  protected readonly todasLasTarjetas = computed(() => this.columnas().flatMap((c) => c.tarjetas));

  protected readonly opcionesResponsable = computed<OpcionSelect[]>(() => {
    const porId = new Map<string, string>();
    for (const t of this.todasLasTarjetas()) {
      if (t.responsable && t.responsable_nombre) porId.set(t.responsable, t.responsable_nombre);
    }
    return [...porId.entries()]
      .map(([valor, etiqueta]) => ({ valor, etiqueta }))
      .sort((a, b) => a.etiqueta.localeCompare(b.etiqueta, 'es'));
  });
  protected readonly opcionesTipo = computed<OpcionSelect[]>(() =>
    [...new Set(this.todasLasTarjetas().map((t) => t.tipo))].map((valor) => ({
      valor,
      etiqueta: ETIQUETAS_TIPO_TAREA[valor as TipoTarea] ?? valor,
    })),
  );
  protected readonly opcionesEpica = computed<OpcionSelect[]>(() => {
    const porClave = new Map<string, string>();
    for (const t of this.todasLasTarjetas()) {
      if (t.epica_clave) porClave.set(t.epica_clave, t.epica_nombre || t.epica_clave);
    }
    return [...porClave.entries()].map(([valor, etiqueta]) => ({ valor, etiqueta }));
  });
  protected readonly opcionesMover = computed<OpcionSelect[]>(() =>
    this.columnas().map((c) => ({ valor: c.id, etiqueta: c.nombre })),
  );

  protected readonly hayFiltros = computed(
    () => !!(this.texto().trim() || this.responsable() || this.tipo() || this.epica()),
  );

  /** Las columnas con los filtros de pantalla aplicados (los de texto, responsable, tipo y épica). */
  protected readonly columnasVisibles = computed(() => {
    const q = this.texto().trim().toLowerCase();
    const responsable = this.responsable();
    const tipo = this.tipo();
    const epica = this.epica();
    if (!q && !responsable && !tipo && !epica) return this.columnas();
    return this.columnas().map((c) => {
      const tarjetas = c.tarjetas.filter(
        (t) =>
          (!q || t.codigo.toLowerCase().includes(q) || t.nombre.toLowerCase().includes(q)) &&
          (!responsable || t.responsable === responsable) &&
          (!tipo || t.tipo === tipo) &&
          (!epica || t.epica_clave === epica),
      );
      return { ...c, tarjetas };
    });
  });

  protected readonly totalVisible = computed(() =>
    this.columnasVisibles().reduce((n, c) => n + c.tarjetas.length, 0),
  );

  private soloMiasAplicado = false;

  constructor() {
    this.cronometro.cargar();
    effect(() => {
      // El valor inicial del filtro «solo mis tareas» se aplica una vez por tablero.
      const inicial = this.soloMiasInicial();
      if (!this.soloMiasAplicado) {
        this.soloMias.set(inicial);
        this.soloMiasAplicado = true;
      }
    });
    effect(() => {
      this.cargar(this.proyectoId(), this.soloMias());
    });
  }

  protected diasDelSprint(): number | null {
    return diasRestantes(this.config()?.sprint_activo?.fecha_fin ?? null, this.hoy);
  }

  protected recargar(): void {
    this.cargar(this.proyectoId(), this.soloMias(), true);
  }

  private cargar(proyecto: string, soloMias: boolean, silencioso = false): void {
    if (!silencioso) this.cargando.set(true);
    this.error.set(false);
    this.servicio.tarjetas(proyecto, { mis_tareas: soloMias }).subscribe({
      next: (datos) => {
        this.columnas.set(datos.columnas);
        this.sinColumna.set(datos.sin_columna);
        this.config.set(datos.tablero);
        this.miRecurso.set(datos.mi_recurso?.id ?? null);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected limpiarFiltros(): void {
    this.texto.set('');
    this.responsable.set(null);
    this.tipo.set(null);
    this.epica.set(null);
  }

  protected colorColumna(estado: EstadoTarea): string {
    return COLOR_COLUMNA[estado];
  }
  protected etiquetaPrioridad(prioridad: Prioridad): string {
    return ETIQUETAS_PRIORIDAD[prioridad] ?? prioridad;
  }
  protected iniciales(nombre: string | null): string {
    return iniciales(nombre);
  }
  protected porcentaje(t: Tarjeta): number {
    return porcentajeHoras(t);
  }
  protected excede(t: Tarjeta): boolean {
    return excedeEstimacion(t);
  }
  protected horas(valor: string | number): string {
    return formatearDuracion(Number(valor));
  }

  // --- Arrastrar y soltar -------------------------------------------------------------

  protected iniciarArrastre(evento: DragEvent, tarjeta: Tarjeta): void {
    if (this.guardando() || tarjeta.bloqueada_por_jira) {
      evento.preventDefault();
      return;
    }
    this.arrastrada.set(tarjeta);
    evento.dataTransfer?.setData('text/plain', tarjeta.id);
    if (evento.dataTransfer) evento.dataTransfer.effectAllowed = 'move';
  }

  protected terminarArrastre(): void {
    this.arrastrada.set(null);
    this.columnaDestino.set(null);
  }

  protected sobreColumna(evento: DragEvent, columna: ColumnaTarjetas): void {
    if (!this.arrastrada()) return;
    evento.preventDefault();
    this.columnaDestino.set(columna.id);
  }

  protected soltarEn(evento: DragEvent, columna: ColumnaTarjetas, posicion: number | null = null): void {
    evento.preventDefault();
    evento.stopPropagation();
    const tarjeta = this.arrastrada();
    this.terminarArrastre();
    if (tarjeta) this.mover(tarjeta, columna, posicion);
  }

  /** «Mover a» desde la tarjeta: alternativa para teclado y pantallas táctiles. */
  protected moverA(tarjeta: Tarjeta, columnaId: string | null): void {
    const columna = this.columnas().find((c) => c.id === columnaId);
    if (columna) this.mover(tarjeta, columna, null);
  }

  private columnaDe(tarjeta: Tarjeta): ColumnaTarjetas | undefined {
    return this.columnas().find((c) => c.tarjetas.some((t) => t.id === tarjeta.id));
  }

  private mover(tarjeta: Tarjeta, destino: ColumnaTarjetas, posicion: number | null, nota?: string): void {
    const origen = this.columnaDe(tarjeta);
    if (!origen || this.guardando()) return;
    if (origen.id === destino.id && posicion === null) return;
    if (destino.estado === 'BLOQUEADA' && origen.estado !== 'BLOQUEADA' && nota === undefined) {
      this.notaBloqueo.set('');
      this.bloqueo.set({ tarjeta, columna: destino });
      return;
    }

    const anterior = this.columnas();
    this.columnas.set(moverEnColumnas(anterior, tarjeta.id, destino.id, destino.estado, posicion));
    this.guardando.set(tarjeta.id);
    this.servicio
      .mover(tarjeta.id, { columna: destino.id, posicion, actualizado_en: tarjeta.actualizado_en, nota })
      .subscribe({
        next: (actualizada) => {
          this.guardando.set(null);
          this.columnas.update((cs) =>
            cs.map((c) => ({ ...c, tarjetas: c.tarjetas.map((t) => (t.id === actualizada.id ? actualizada : t)) })),
          );
        },
        error: (respuesta) => {
          this.guardando.set(null);
          this.columnas.set(anterior);
          const conflicto = respuesta?.status === 409;
          this.toast.mostrar({
            tipo: 'error',
            mensaje: conflicto
              ? 'La tarjeta cambió mientras la movía. Se recargó el tablero.'
              : mensajeDeError(respuesta, 'No se pudo mover la tarjeta.'),
          });
          if (conflicto) this.recargar();
        },
      });
  }

  protected confirmarBloqueo(): void {
    const pendiente = this.bloqueo();
    const nota = this.notaBloqueo().trim();
    if (!pendiente || !nota) return;
    this.bloqueo.set(null);
    this.mover(pendiente.tarjeta, pendiente.columna, null, nota);
  }

  protected cancelarBloqueo(): void {
    this.bloqueo.set(null);
  }

  // --- Registro de tiempo y actividades -----------------------------------------------------

  protected cerrarTiempo(): void {
    this.tarjetaTiempo.set(null);
    this.tiempoMedido.set(null);
  }

  protected tiempoRegistrado(): void {
    this.cerrarTiempo();
    this.refrescoPanel.update((n) => n + 1);
    this.recargar();
  }

  /** «Registrar tiempo» desde el panel lateral: se busca la tarjeta del tablero por su id. */
  protected registrarDesdePanel(tareaId: string): void {
    const tarjeta = this.todasLasTarjetas().find((t) => t.id === tareaId);
    if (tarjeta) this.tarjetaTiempo.set(tarjeta);
  }

  // --- Cronómetro ------------------------------------------------------------------------

  protected puedeCronometrar(t: Tarjeta): boolean {
    const mia = this.miRecurso();
    return !!mia && t.responsable === mia && t.estado !== 'CANCELADA';
  }

  protected iniciarCronometro(t: Tarjeta): void {
    this.cronometroOcupado.set(true);
    this.cronometro.iniciar(t.id).subscribe({
      next: () => this.cronometroOcupado.set(false),
      error: (respuesta) => {
        this.cronometroOcupado.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo iniciar el cronómetro.') });
      },
    });
  }

  /** Detiene el cronómetro y abre el registro de tiempo con lo medido. */
  protected detenerCronometro(): void {
    this.cronometroOcupado.set(true);
    this.cronometro.detener().subscribe({
      next: (medido) => {
        this.cronometroOcupado.set(false);
        // La tarjeta puede no estar en este tablero (otro proyecto): basta con lo que muestra el formulario.
        const tarjeta =
          this.todasLasTarjetas().find((x) => x.id === medido.tarea) ??
          ({ id: medido.tarea, codigo: medido.tarea_codigo, nombre: medido.tarea_nombre } as Tarjeta);
        this.tiempoMedido.set(medido);
        this.tarjetaTiempo.set(tarjeta);
      },
      error: (respuesta) => {
        this.cronometroOcupado.set(false);
        this.cronometro.cargar(true);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo detener el cronómetro.') });
      },
    });
  }

  protected async descartarCronometro(): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Descartar el cronómetro',
      mensaje: 'Se perderá el tiempo medido y no se registrará nada.',
      textoConfirmar: 'Descartar',
    });
    if (!confirmado) return;
    this.cronometroOcupado.set(true);
    this.cronometro.descartar().subscribe({
      next: () => this.cronometroOcupado.set(false),
      error: (respuesta) => {
        this.cronometroOcupado.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo descartar el cronómetro.') });
      },
    });
  }

  protected relojTexto(): string {
    return formatoReloj(this.cronometro.segundos());
  }

  protected actividadCreada(): void {
    this.nuevaAbierta.set(false);
    this.recargar();
  }
}
