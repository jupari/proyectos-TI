import { ChangeDetectionStrategy, Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import {
  ETIQUETAS_PRIORIDAD,
  ETIQUETAS_TIPO_TAREA,
  Prioridad,
  TipoTarea,
} from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { Boton } from '../../../shared/ui/boton/boton';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { Textarea } from '../../../shared/ui/textarea/textarea';
import { hoyIso } from '../../proyectos/detalle/linea-tiempo/linea-tiempo.utils';
import { TableroAgilService } from '../data/tablero-agil.service';
import { mensajeDeError, parsearDuracion } from '../tablero-agil.utils';

function sumarDias(iso: string, dias: number): string {
  const fecha = new Date(`${iso}T00:00:00`);
  fecha.setDate(fecha.getDate() + dias);
  return hoyIso(fecha);
}

/** «+ Actividad»: formulario corto para crear una tarea del proyecto a nombre del recurso.
 * Si el proyecto ya está en ejecución el servidor exige el motivo de la nueva actividad. */
@Component({
  selector: 'app-nueva-actividad',
  templateUrl: './nueva-actividad.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Boton, Datepicker, FormsModule, Input, Modal, Select, Textarea],
})
export class NuevaActividad {
  private readonly servicio = inject(TableroAgilService);
  private readonly toast = inject(ToastService);

  readonly abierto = input(false);
  readonly proyectoId = input.required<string>();
  /** Recurso al que queda asignada la actividad (el del usuario); `null` si no tiene. */
  readonly recursoId = input<string | null>(null);
  readonly horasPorJornada = input(8);
  readonly cerrar = output<void>();
  readonly creada = output<void>();

  protected readonly tipos: OpcionSelect[] = (
    ['ACTIVIDAD', 'TAREA', 'INCIDENCIA', 'CAMBIO', 'REUNION', 'HISTORIA'] as TipoTarea[]
  ).map((valor) => ({ valor, etiqueta: ETIQUETAS_TIPO_TAREA[valor] }));
  protected readonly prioridades: OpcionSelect[] = (['BAJA', 'MEDIA', 'ALTA', 'CRITICA'] as Prioridad[]).map(
    (valor) => ({ valor, etiqueta: ETIQUETAS_PRIORIDAD[valor] }),
  );

  protected readonly hoy = hoyIso();
  protected readonly nombre = signal('');
  protected readonly descripcion = signal('');
  protected readonly tipo = signal<string | null>('ACTIVIDAD');
  protected readonly prioridad = signal<string | null>('MEDIA');
  protected readonly inicio = signal(this.hoy);
  protected readonly fin = signal(sumarDias(this.hoy, 7));
  protected readonly estimado = signal('');
  protected readonly motivo = signal('');
  protected readonly guardando = signal(false);
  protected readonly errorServidor = signal('');
  protected readonly intento = signal(false);

  protected readonly horas = computed(() => parsearDuracion(this.estimado(), this.horasPorJornada()));
  protected readonly errorNombre = computed(() =>
    this.intento() && !this.nombre().trim() ? 'Escriba el nombre de la actividad.' : '',
  );
  protected readonly errorEstimado = computed(() =>
    this.intento() && this.horas() === null ? 'Escriba una estimación, por ejemplo 8h o 2d.' : '',
  );
  protected readonly errorFechas = computed(() =>
    this.fin() && this.inicio() && this.fin() < this.inicio() ? 'La fecha fin no puede ser anterior al inicio.' : '',
  );

  constructor() {
    effect(() => {
      if (this.abierto()) {
        this.nombre.set('');
        this.descripcion.set('');
        this.tipo.set('ACTIVIDAD');
        this.prioridad.set('MEDIA');
        this.inicio.set(this.hoy);
        this.fin.set(sumarDias(this.hoy, 7));
        this.estimado.set('');
        this.motivo.set('');
        this.errorServidor.set('');
        this.intento.set(false);
      }
    });
  }

  protected guardar(): void {
    this.intento.set(true);
    const horas = this.horas();
    if (!this.nombre().trim() || horas === null || this.errorFechas() || !this.inicio() || !this.fin()) return;

    this.guardando.set(true);
    this.errorServidor.set('');
    this.servicio
      .crearActividad({
        proyecto: this.proyectoId(),
        fase: null,
        tarea_padre: null,
        nombre: this.nombre().trim(),
        descripcion: this.descripcion().trim(),
        tipo: this.tipo() ?? 'ACTIVIDAD',
        prioridad: this.prioridad() ?? 'MEDIA',
        responsable: this.recursoId(),
        fecha_inicio_plan: this.inicio(),
        fecha_fin_plan: this.fin(),
        fecha_inicio_real: null,
        fecha_fin_real: null,
        horas_estimadas: horas,
        motivo_creacion: this.motivo().trim(),
      })
      .subscribe({
        next: (tarea) => {
          this.guardando.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: `Actividad ${tarea.codigo} creada.` });
          this.creada.emit();
        },
        error: (respuesta) => {
          this.guardando.set(false);
          this.errorServidor.set(mensajeDeError(respuesta, 'No se pudo crear la actividad.'));
        },
      });
  }
}
