import { ChangeDetectionStrategy, Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { ToastService } from '../../../core/ui/toast.service';
import { Boton } from '../../../shared/ui/boton/boton';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { Textarea } from '../../../shared/ui/textarea/textarea';
import { hoyIso } from '../../proyectos/detalle/linea-tiempo/linea-tiempo.utils';
import { Tarjeta, TiempoMedido } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { formatearDuracion, mensajeDeError, parsearDuracion } from '../tablero-agil.utils';

/** «Log work» de una tarjeta: tiempo al estilo Jira («2h 30m», «1d»), fecha, comentario y
 * tiempo restante. El servidor lo suma al registro diario que sigue el flujo de aprobación. */
@Component({
  selector: 'app-registrar-tiempo',
  templateUrl: './registrar-tiempo.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Boton, Datepicker, FormsModule, Input, Modal, Textarea],
})
export class RegistrarTiempo {
  private readonly servicio = inject(TableroAgilService);
  private readonly toast = inject(ToastService);

  readonly tarjeta = input<Tarjeta | null>(null);
  /** Tiempo medido con el cronómetro: precarga el formulario y marca el registro como tal. */
  readonly medido = input<TiempoMedido | null>(null);
  readonly horasPorJornada = input(8);
  readonly cerrar = output<void>();
  readonly registrado = output<void>();

  protected readonly hoy = hoyIso();
  protected readonly tiempo = signal('');
  protected readonly fecha = signal(this.hoy);
  protected readonly comentario = signal('');
  protected readonly restante = signal('');
  protected readonly guardando = signal(false);
  protected readonly errorServidor = signal('');
  protected readonly intento = signal(false);

  protected readonly horas = computed(() => parsearDuracion(this.tiempo(), this.horasPorJornada()));
  protected readonly horasRestantes = computed(() =>
    this.restante().trim() ? parsearDuracion(this.restante(), this.horasPorJornada()) : null,
  );
  protected readonly errorTiempo = computed(() => {
    if (!this.intento() && !this.tiempo()) return '';
    if (this.horas() === null) return 'Escriba un tiempo válido, por ejemplo 2h 30m, 90m o 1d.';
    if ((this.horas() ?? 0) > 24) return 'Un registro no puede superar las 24 horas.';
    return '';
  });
  protected readonly errorRestante = computed(() =>
    this.restante().trim() && this.horasRestantes() === null ? 'Tiempo restante no válido.' : '',
  );
  protected readonly resumenTiempo = computed(() => {
    const horas = this.horas();
    return horas ? `Se registrarán ${formatearDuracion(horas)} (${horas} h).` : '';
  });

  constructor() {
    effect(() => {
      // Cada vez que se abre sobre otra tarjeta, el formulario empieza limpio.
      this.tarjeta();
      const medido = this.medido();
      this.tiempo.set(medido ? formatearDuracion(medido.horas) : '');
      this.fecha.set(medido?.fecha ?? this.hoy);
      this.comentario.set('');
      this.restante.set('');
      this.errorServidor.set('');
      this.intento.set(false);
    });
  }

  protected guardar(): void {
    const tarjeta = this.tarjeta();
    this.intento.set(true);
    const horas = this.horas();
    if (!tarjeta || horas === null || horas > 24 || this.errorRestante() || !this.fecha()) return;

    this.guardando.set(true);
    this.errorServidor.set('');
    this.servicio
      .registrarTiempo({
        tarea: tarjeta.id,
        fecha: this.fecha(),
        horas,
        comentario: this.comentario().trim(),
        horas_restantes: this.horasRestantes(),
        hora_inicio: this.medido()?.hora_inicio ?? null,
        origen: this.medido() ? 'CRONOMETRO' : 'TABLERO',
      })
      .subscribe({
        next: (trabajo) => {
          this.guardando.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: `Se registraron ${formatearDuracion(horas)} en ${tarjeta.codigo}.` });
          for (const aviso of trabajo.advertencias ?? []) {
            this.toast.mostrar({ tipo: 'alerta', mensaje: aviso });
          }
          this.registrado.emit();
        },
        error: (respuesta) => {
          this.guardando.set(false);
          this.errorServidor.set(mensajeDeError(respuesta, 'No se pudo registrar el tiempo.'));
        },
      });
  }
}
