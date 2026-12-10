import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Observable, catchError, concatMap, from, map, of, toArray } from 'rxjs';

import { TareaMiTrabajo } from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../shared/pipes';
import { Boton } from '../../../shared/ui/boton/boton';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { hoyIso } from '../../proyectos/detalle/linea-tiempo/linea-tiempo.utils';
import { TableroService } from '../../tablero/data/tablero.service';
import { RegistroTrabajo } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import {
  CeldaHoja,
  FilaHoja,
  Operacion,
  TareaHoja,
  celdaDe,
  construirFilas,
  diasDeSemana,
  lunesDe,
  planearCambios,
  sumarDias,
  textoCelda,
  totalDia,
  totalFila,
} from '../hoja-tiempos.utils';
import { formatearDuracion, mensajeDeError } from '../tablero-agil.utils';

const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];
const JORNADA = 8;
const ESTADO_ETIQUETA: Record<string, string> = {
  BORRADOR: 'Borrador',
  ENVIADO: 'Enviado a aprobación',
  APROBADO: 'Aprobado',
  RECHAZADO: 'Rechazado',
  MIXTO: 'Varios estados',
};
const ESTADO_PUNTO: Record<string, string> = {
  BORRADOR: 'bg-neutro-400',
  ENVIADO: 'bg-alerta',
  APROBADO: 'bg-exito',
  RECHAZADO: 'bg-peligro',
  MIXTO: 'bg-primario-400',
};

/** «Mis horas de la semana»: cuadrícula tarea × día sobre el tiempo registrado en las tareas.
 * Cada celda crea, ajusta o elimina el registro de ese día; lo ya enviado o aprobado queda
 * bloqueado (se corrige con otro registro desde la tarjeta). */
@Component({
  selector: 'app-hoja-tiempos',
  templateUrl: './hoja-tiempos.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [Boton, FechaCortaPipe, FormsModule, RouterLink, Select],
})
export class HojaTiempos {
  private readonly servicio = inject(TableroAgilService);
  private readonly tablero = inject(TableroService);
  private readonly toast = inject(ToastService);

  protected readonly hoy = hoyIso();
  protected readonly lunes = signal(lunesDe(this.hoy));
  protected readonly dias = computed(() => diasDeSemana(this.lunes()));
  protected readonly domingo = computed(() => sumarDias(this.lunes(), 6));
  protected readonly esSemanaActual = computed(() => this.lunes() === lunesDe(this.hoy));

  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly sinRecurso = signal(false);
  protected readonly guardando = signal(false);
  protected readonly enviando = signal(false);

  protected readonly trabajos = signal<RegistroTrabajo[]>([]);
  protected readonly misTareas = signal<TareaMiTrabajo[]>([]);
  protected readonly extras = signal<TareaHoja[]>([]);
  protected readonly entradas = signal<Record<string, string>>({});
  protected readonly invalidas = signal<Set<string>>(new Set());
  protected readonly tareaAgregar = signal<string | null>(null);

  protected readonly filas = computed(() => construirFilas(this.trabajos(), this.extras()));
  protected readonly hayCambios = computed(() => Object.keys(this.entradas()).length > 0);
  protected readonly totalSemana = computed(() =>
    this.dias().reduce((suma, dia) => suma + totalDia(this.filas(), dia), 0),
  );
  protected readonly pendientesDeEnvio = computed(() =>
    this.trabajos().filter((t) => t.estado_aprobacion === 'BORRADOR' || t.estado_aprobacion === 'RECHAZADO').length,
  );

  protected readonly opcionesAgregar = computed<OpcionSelect[]>(() => {
    const presentes = new Set(this.filas().map((f) => f.tarea));
    return this.misTareas()
      .filter((t) => !presentes.has(t.id) && t.estado !== 'COMPLETADA' && t.estado !== 'CANCELADA')
      .map((t) => ({ valor: t.id, etiqueta: `${t.proyecto_codigo} · ${t.codigo} — ${t.nombre}` }));
  });

  constructor() {
    this.tablero.miTrabajo().subscribe({
      next: (datos) => {
        if (!datos.recurso) {
          this.sinRecurso.set(true);
          this.cargando.set(false);
          return;
        }
        this.misTareas.set(datos.tareas.filter((t) => t.responsable_id === datos.recurso?.id));
        this.cargar();
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected cargar(): void {
    this.cargando.set(true);
    this.error.set(false);
    this.servicio.trabajosDelRango(this.lunes(), this.domingo()).subscribe({
      next: (r) => {
        this.trabajos.set(r.results);
        this.entradas.set({});
        this.invalidas.set(new Set());
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected irA(semanas: number): void {
    if (this.hayCambios() && !window.confirm('Hay cambios sin guardar en esta semana. ¿Descartarlos?')) return;
    this.lunes.set(semanas === 0 ? lunesDe(this.hoy) : sumarDias(this.lunes(), semanas * 7));
    this.extras.set([]);
    this.cargar();
  }

  protected etiquetaDia(dia: string): string {
    const [a, m, d] = dia.split('-').map(Number);
    return `${DIAS[(new Date(a, m - 1, d).getDay() + 6) % 7]} ${d}`;
  }

  protected celda(fila: FilaHoja, dia: string): CeldaHoja {
    return celdaDe(fila, dia);
  }
  protected clave(fila: FilaHoja, dia: string): string {
    return `${fila.tarea}|${dia}`;
  }
  protected valor(fila: FilaHoja, dia: string): string {
    return this.entradas()[this.clave(fila, dia)] ?? textoCelda(celdaDe(fila, dia));
  }
  protected cambiar(fila: FilaHoja, dia: string, texto: string): void {
    const clave = this.clave(fila, dia);
    this.entradas.update((e) => ({ ...e, [clave]: texto }));
    this.invalidas.update((s) => {
      const nuevo = new Set(s);
      nuevo.delete(clave);
      return nuevo;
    });
  }
  protected totalDia(dia: string): number {
    return totalDia(this.filas(), dia);
  }
  protected totalFila(fila: FilaHoja): number {
    return totalFila(fila, this.dias());
  }
  protected formato(horas: number): string {
    return horas ? formatearDuracion(horas) : '—';
  }
  protected etiquetaEstado(estado: string | null): string {
    return estado ? (ESTADO_ETIQUETA[estado] ?? estado) : '';
  }
  protected puntoEstado(estado: string | null): string {
    return estado ? (ESTADO_PUNTO[estado] ?? 'bg-neutro-400') : '';
  }
  protected superaJornada(dia: string): boolean {
    return this.totalDia(dia) > JORNADA;
  }
  protected motivo(celda: CeldaHoja): string {
    return celda.trabajos.find((t) => t.motivo_rechazo)?.motivo_rechazo ?? '';
  }

  protected agregarFila(): void {
    const id = this.tareaAgregar();
    const tarea = this.misTareas().find((t) => t.id === id);
    if (!tarea) return;
    this.extras.update((e) => [
      ...e,
      { tarea: tarea.id, codigo: tarea.codigo, nombre: tarea.nombre, proyecto: tarea.proyecto_codigo },
    ]);
    this.tareaAgregar.set(null);
  }

  protected guardar(): void {
    const { operaciones, errores } = planearCambios(this.filas(), this.entradas(), JORNADA);
    this.invalidas.set(new Set(errores));
    if (errores.length > 0) {
      this.toast.mostrar({ tipo: 'error', mensaje: 'Revise las celdas marcadas: use un tiempo válido, por ejemplo 2h 30m.' });
      return;
    }
    if (operaciones.length === 0) {
      this.entradas.set({});
      return;
    }
    this.guardando.set(true);
    from(operaciones)
      .pipe(
        concatMap((op) => this.ejecutar(op)),
        toArray(),
      )
      .subscribe((resultados) => {
        this.guardando.set(false);
        const fallos = resultados.filter((r): r is string => r !== null);
        if (fallos.length === 0) {
          this.toast.mostrar({ tipo: 'exito', mensaje: `Se guardaron ${operaciones.length} cambio(s).` });
        } else {
          this.toast.mostrar({
            tipo: 'error',
            mensaje: `${fallos.length} de ${operaciones.length} cambio(s) no se guardaron: ${fallos[0]}`,
          });
        }
        this.cargar();
      });
  }

  /** Devuelve `null` si salió bien, o el mensaje del error. */
  private ejecutar(op: Operacion): Observable<string | null> {
    const llamada: Observable<unknown> =
      op.tipo === 'crear'
        ? this.servicio.registrarTiempo({ tarea: op.tarea, fecha: op.fecha, horas: op.horas })
        : op.tipo === 'cambiar'
          ? this.servicio.cambiarTrabajo(op.id, op.horas)
          : this.servicio.eliminarTrabajo(op.id);
    return llamada.pipe(
      map((): string | null => null),
      catchError((respuesta) => of(mensajeDeError(respuesta, 'Error al guardar.'))),
    );
  }

  protected enviar(): void {
    this.enviando.set(true);
    this.servicio.enviarTrabajos(this.lunes(), this.domingo()).subscribe({
      next: (r) => {
        this.enviando.set(false);
        this.toast.mostrar({
          tipo: r.enviados ? 'exito' : 'info',
          mensaje: r.enviados ? `Se enviaron ${r.enviados} registro(s) a aprobación.` : 'No había nada por enviar.',
        });
        this.cargar();
      },
      error: (respuesta) => {
        this.enviando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo enviar a aprobación.') });
      },
    });
  }
}
