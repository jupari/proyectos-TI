import { ChangeDetectionStrategy, Component, computed, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { ETIQUETAS_ESTADO_APROBACION } from '../../../core/models';
import { HorasPipe } from '../../../shared/pipes';
import { Badge } from '../../../shared/ui/badge/badge';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { TiempoTrabajado } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { hoyIso } from '../../proyectos/detalle/linea-tiempo/linea-tiempo.utils';
import {
  errorDeRango,
  etiquetaDia,
  mesEnCurso,
  porcentajeDe,
  ultimosDias,
} from './tiempo-trabajado.utils';

type Carga = 'cargando' | 'listo' | 'error';

/** Tiempo trabajado por día en un proyecto: cuánto dedicó cada recurso y a qué actividades, con
 * lo registrado en el tablero, lo importado de Jira/Tempo y lo cargado a mano. Quien gestiona el
 * proyecto filtra por recurso; un recurso solo ve su propio tiempo (lo impone el servidor). */
@Component({
  selector: 'app-tiempo-trabajado',
  templateUrl: './tiempo-trabajado.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Badge, Datepicker, FormsModule, HorasPipe, Select],
})
export class TiempoTrabajadoPanel {
  private readonly servicio = inject(TableroAgilService);

  readonly proyectoId = input.required<string>();

  protected readonly hoy = hoyIso();
  protected readonly desde = signal(ultimosDias(this.hoy, 14).desde);
  protected readonly hasta = signal(this.hoy);
  protected readonly recurso = signal('');

  protected readonly datos = signal<TiempoTrabajado | null>(null);
  protected readonly carga = signal<Carga>('cargando');
  protected readonly errorRango = computed(() => errorDeRango(this.desde(), this.hasta()));

  protected readonly etiquetaAprobacion = ETIQUETAS_ESTADO_APROBACION as Record<string, string>;
  protected readonly etiquetaDia = etiquetaDia;

  protected readonly opcionesRecurso = computed<OpcionSelect[]>(() => [
    { valor: '', etiqueta: 'Todos los recursos' },
    ...(this.datos()?.recursos ?? []).map((r) => ({ valor: r.id, etiqueta: r.nombre })),
  ]);
  protected readonly maximoDia = computed(() =>
    Math.max(0, ...(this.datos()?.dias ?? []).map((d) => d.horas)),
  );
  protected readonly maximoRecurso = computed(() =>
    Math.max(0, ...(this.datos()?.por_recurso ?? []).map((r) => r.horas)),
  );
  protected readonly porcentajeDe = porcentajeDe;

  constructor() {
    queueMicrotask(() => this.cargar());
  }

  protected rapido(tipo: '7' | '14' | '30' | 'mes'): void {
    const rango = tipo === 'mes' ? mesEnCurso(this.hoy) : ultimosDias(this.hoy, Number(tipo));
    this.desde.set(rango.desde);
    this.hasta.set(rango.hasta);
    this.cargar();
  }

  protected elegirRecurso(id: string): void {
    this.recurso.set(id);
    this.cargar();
  }

  protected cargar(): void {
    if (this.errorRango()) return;
    this.carga.set('cargando');
    this.servicio
      .tiempoTrabajado(this.proyectoId(), {
        desde: this.desde(),
        hasta: this.hasta(),
        recurso: this.recurso() || undefined,
      })
      .subscribe({
        next: (d) => {
          this.datos.set(d);
          this.carga.set('listo');
        },
        error: () => this.carga.set('error'),
      });
  }
}
