import { ChangeDetectionStrategy, Component, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { ETIQUETAS_ESTADO_TAREA, EstadoTarea } from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { Boton } from '../../../shared/ui/boton/boton';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { ConfiguracionTablero } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { ColumnaEdicion, mensajeDeError, moverColumna, validarColumnas } from '../tablero-agil.utils';

/** Ventana para configurar el tablero del proyecto: columnas (nombre, estado, límite de tareas en
 * curso, orden), duración del sprint y horas de la jornada. Solo la abre quien gestiona el proyecto. */
@Component({
  selector: 'app-configurar-tablero',
  templateUrl: './configurar.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Boton, FormsModule, Input, Modal, Select],
})
export class ConfigurarTablero {
  private readonly servicio = inject(TableroAgilService);
  private readonly toast = inject(ToastService);

  readonly abierto = input(false);
  readonly proyectoId = input.required<string>();
  readonly config = input<ConfiguracionTablero | null>(null);
  readonly cerrar = output<void>();
  readonly guardado = output<ConfiguracionTablero>();

  protected readonly opcionesEstado: OpcionSelect[] = (Object.keys(ETIQUETAS_ESTADO_TAREA) as EstadoTarea[]).map(
    (valor) => ({ valor, etiqueta: ETIQUETAS_ESTADO_TAREA[valor] }),
  );

  protected readonly columnas = signal<ColumnaEdicion[]>([]);
  protected readonly duracion = signal('14');
  protected readonly jornada = signal('8');
  protected readonly guardando = signal(false);
  protected readonly errorForm = signal('');
  private siguienteClave = 1;

  constructor() {
    // Cada vez que se abre la ventana se parte de lo que tiene el servidor.
    effect(() => {
      const config = this.config();
      if (!this.abierto() || !config) return;
      this.columnas.set(
        config.columnas.map((c) => ({
          clave: this.siguienteClave++,
          id: c.id,
          nombre: c.nombre,
          estado: c.estado,
          limite_wip: c.limite_wip,
        })),
      );
      this.duracion.set(String(config.duracion_sprint_dias));
      this.jornada.set(String(Number(config.horas_por_jornada)));
      this.errorForm.set('');
    });
  }

  protected cambiar(clave: number, cambios: Partial<ColumnaEdicion>): void {
    this.columnas.update((lista) => lista.map((c) => (c.clave === clave ? { ...c, ...cambios } : c)));
  }

  protected cambiarLimite(clave: number, texto: string): void {
    const limpio = texto.trim();
    this.cambiar(clave, { limite_wip: limpio === '' ? null : Number(limpio) });
  }

  protected agregar(): void {
    this.columnas.update((lista) => [
      ...lista,
      { clave: this.siguienteClave++, id: null, nombre: '', estado: 'EN_PROGRESO', limite_wip: null },
    ]);
  }

  protected quitar(clave: number): void {
    this.columnas.update((lista) => lista.filter((c) => c.clave !== clave));
  }

  protected mover(indice: number, delta: number): void {
    this.columnas.update((lista) => moverColumna(lista, indice, delta));
  }

  protected guardar(): void {
    const columnas = this.columnas();
    const problema = validarColumnas(columnas);
    if (problema) {
      this.errorForm.set(problema);
      return;
    }
    const dias = Number(this.duracion());
    const horas = Number(this.jornada().replace(',', '.'));
    if (!Number.isInteger(dias) || dias < 1 || dias > 60) {
      this.errorForm.set('La duración del sprint debe ser de 1 a 60 días.');
      return;
    }
    if (!(horas >= 1 && horas <= 24)) {
      this.errorForm.set('Las horas de la jornada deben estar entre 1 y 24.');
      return;
    }
    this.errorForm.set('');
    this.guardando.set(true);
    this.servicio
      .configurarTablero(this.proyectoId(), {
        duracion_sprint_dias: dias,
        horas_por_jornada: horas,
        columnas: columnas.map((c) => ({
          id: c.id,
          nombre: c.nombre.trim(),
          estado: c.estado,
          limite_wip: c.limite_wip,
        })),
      })
      .subscribe({
        next: (config) => {
          this.guardando.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: 'Tablero configurado.' });
          this.guardado.emit(config);
        },
        error: (respuesta) => {
          this.guardando.set(false);
          this.errorForm.set(mensajeDeError(respuesta, 'No se pudo guardar la configuración.'));
        },
      });
  }
}
