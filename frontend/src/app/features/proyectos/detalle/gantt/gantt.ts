import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal } from '@angular/core';

import {
  ETIQUETAS_ESTADO_HITO,
  ETIQUETAS_ESTADO_TAREA,
  ETIQUETAS_TIPO_TAREA,
  EstadoHito,
  EstadoTarea,
  FaseProyecto,
  Hito,
  TipoTarea,
} from '../../../../core/models';
import { FechaCortaPipe } from '../../../../shared/pipes';
import { TareaLista } from '../../../tareas/data/tareas.model';
import { TareasService } from '../../../tareas/data/tareas.service';
import { columnaDeFecha, construirPeriodosSemana, rangoFechasDe } from '../cronograma.utils';
import { hoyIso } from '../linea-tiempo/linea-tiempo.utils';
import { agruparMeses, construirFilasGantt } from './gantt.utils';

/** Ancho de cada semana en píxeles. */
const ANCHO_SEMANA = 28;

const COLORES: Record<string, string> = {
  TAREA: '#2563EB',
  ACTIVIDAD: '#0D9488',
  INCIDENCIA: '#F59E0B',
  CAMBIO: '#8B5CF6',
  REUNION: '#64748B',
  HISTORIA: '#0EA5E9',
  HITO: '#16A34A',
  FINALIZADA: '#9CA3AF',
};

const LEYENDA: { clave: string; texto: string }[] = [
  { clave: 'TAREA', texto: 'Tarea' },
  { clave: 'ACTIVIDAD', texto: 'Actividad' },
  { clave: 'HISTORIA', texto: 'Historia' },
  { clave: 'CAMBIO', texto: 'Cambio' },
  { clave: 'INCIDENCIA', texto: 'Incidencia' },
  { clave: 'REUNION', texto: 'Reunión' },
  { clave: 'HITO', texto: 'Hito' },
  { clave: 'FINALIZADA', texto: 'Finalizada' },
];

/** Diagrama de Gantt semanal de seguimiento: filas por fase con sus tareas e
 * hitos, tabla de datos a la izquierda y barras por semana a la derecha. Es de lectura. */
@Component({
  selector: 'app-gantt-seguimiento',
  templateUrl: './gantt.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FechaCortaPipe],
})
export class GanttSeguimiento {
  private readonly tareasService = inject(TareasService);

  readonly proyectoId = input.required<string>();
  readonly fases = input.required<FaseProyecto[]>();
  readonly hitos = input.required<Hito[]>();

  protected readonly ancho = ANCHO_SEMANA;
  protected readonly leyenda = LEYENDA;
  protected readonly colores = COLORES;
  protected readonly hoy = hoyIso();

  protected readonly tareas = signal<TareaLista[]>([]);
  protected readonly cargando = signal(true);
  protected readonly error = signal(false);

  protected readonly filas = computed(() =>
    construirFilasGantt(
      this.fases(),
      this.tareas(),
      this.hitos(),
      (e) => ETIQUETAS_ESTADO_TAREA[e as EstadoTarea] ?? e,
      (t) => ETIQUETAS_TIPO_TAREA[t as TipoTarea] ?? t,
      (e) => ETIQUETAS_ESTADO_HITO[e as EstadoHito] ?? e,
    ),
  );

  protected readonly semanas = computed(() => {
    const fechas = this.filas().flatMap((f) => (f.clase === 'item' ? [f.inicio, f.fin] : []));
    const rango = rangoFechasDe(fechas);
    return rango ? construirPeriodosSemana(rango.minimo, rango.maximo) : [];
  });
  protected readonly meses = computed(() => agruparMeses(this.semanas()));
  protected readonly plantilla = computed(
    () => `44px 340px 84px 84px 60px 96px 100px repeat(${this.semanas().length}, ${ANCHO_SEMANA}px)`,
  );
  /** Índice (base 1) de la semana de hoy, o 0 si hoy cae fuera del rango. */
  protected readonly semanaHoy = computed(() => {
    const s = this.semanas();
    if (s.length === 0) return 0;
    const [a, m, d] = this.hoy.split('-').map(Number);
    const hoy = new Date(Date.UTC(a, m - 1, d));
    return hoy >= s[0].inicio && hoy <= s[s.length - 1].fin ? columnaDeFecha(this.hoy, s) : 0;
  });
  protected readonly fondoSemanas = `repeating-linear-gradient(to right, transparent 0 ${ANCHO_SEMANA - 1}px, #E5E7EB ${ANCHO_SEMANA - 1}px ${ANCHO_SEMANA}px)`;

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

  protected izquierda(inicio: string): number {
    return (columnaDeFecha(inicio, this.semanas()) - 1) * ANCHO_SEMANA;
  }

  protected largo(inicio: string, fin: string): number {
    const s = this.semanas();
    return (columnaDeFecha(fin, s) - columnaDeFecha(inicio, s) + 1) * ANCHO_SEMANA;
  }
}
