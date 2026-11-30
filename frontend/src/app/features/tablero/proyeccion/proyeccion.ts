import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import {
  ETIQUETAS_ESTADO_PROYECTO,
  FiltrosProyeccion,
  ProyeccionRecursos,
} from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { Boton } from '../../../shared/ui/boton/boton';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { EstadoVacio } from '../../../shared/ui/estado-vacio/estado-vacio';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { Switch } from '../../../shared/ui/switch/switch';
import { TableroService } from '../data/tablero.service';

function aIso(fecha: Date): string {
  const mes = String(fecha.getMonth() + 1).padStart(2, '0');
  const dia = String(fecha.getDate()).padStart(2, '0');
  return `${fecha.getFullYear()}-${mes}-${dia}`;
}

function lunesDeEstaSemana(): string {
  const hoy = new Date();
  const desfase = (hoy.getDay() + 6) % 7;
  hoy.setDate(hoy.getDate() - desfase);
  return aIso(hoy);
}

/** Proyección semanal de los proyectos y sus recursos: las horas de cada persona en cada
 * proyecto, en bloques de 7 días desde la fecha elegida. Se puede leer lo planeado (las
 * asignaciones) o lo ejecutado (horas aprobadas) y bajarlo a Excel. */
@Component({
  selector: 'app-proyeccion-tablero',
  templateUrl: './proyeccion.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, Boton, Datepicker, EstadoVacio, Select, Switch],
})
export class ProyeccionTablero {
  private readonly tableroService = inject(TableroService);
  private readonly toast = inject(ToastService);

  protected readonly desde = signal<string | null>(lunesDeEstaSemana());
  protected readonly semanas = signal<number>(12);
  protected readonly ver = signal<'planeado' | 'ejecutado'>('planeado');
  protected readonly estado = signal<string | null>(null);
  protected readonly soloMios = signal(false);

  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly exportando = signal(false);
  protected readonly datos = signal<ProyeccionRecursos | null>(null);

  protected readonly opcionesSemanas: OpcionSelect[] = [4, 8, 12, 16, 26, 52].map((n) => ({
    valor: String(n),
    etiqueta: `${n} semanas`,
  }));
  protected readonly opcionesVer: OpcionSelect[] = [
    { valor: 'planeado', etiqueta: 'Planeado (asignaciones)' },
    { valor: 'ejecutado', etiqueta: 'Ejecutado (aprobado)' },
  ];
  protected readonly opcionesEstado: OpcionSelect[] = Object.entries(ETIQUETAS_ESTADO_PROYECTO).map(
    ([valor, etiqueta]) => ({ valor, etiqueta }),
  );

  /** Proyectos que el usuario ocultó; empiezan todos abiertos. */
  private readonly cerrados = signal<ReadonlySet<string>>(new Set());
  protected readonly etiquetasSemana = computed(() =>
    (this.datos()?.semanas ?? []).map((s) => {
      const [anio, mes, dia] = s.inicio.split('-').map(Number);
      return new Date(anio, mes - 1, dia).toLocaleDateString('es-CO', {
        day: '2-digit',
        month: 'short',
      });
    }),
  );

  constructor() {
    this.cargar();
  }

  private filtros(): FiltrosProyeccion {
    return {
      desde: this.desde(),
      semanas: this.semanas(),
      ver: this.ver(),
      estado: this.estado(),
      mis_proyectos: this.soloMios(),
    };
  }

  protected cargar(): void {
    this.cargando.set(true);
    this.error.set(false);
    this.tableroService.proyeccion(this.filtros()).subscribe({
      next: (datos) => {
        this.datos.set(datos);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected cambiarSemanas(valor: string | null): void {
    this.semanas.set(Number(valor) || 12);
    this.cargar();
  }

  protected estaAbierto(id: string): boolean {
    return !this.cerrados().has(id);
  }

  protected alternar(id: string): void {
    const copia = new Set(this.cerrados());
    if (copia.has(id)) copia.delete(id);
    else copia.add(id);
    this.cerrados.set(copia);
  }

  /** Las celdas en cero van vacías para que se vea de un vistazo dónde hay trabajo. */
  protected horas(valor: number): string {
    return valor === 0
      ? ''
      : valor.toLocaleString('es-CO', { minimumFractionDigits: 0, maximumFractionDigits: 1 });
  }

  protected exportar(): void {
    this.exportando.set(true);
    this.tableroService.exportarProyeccion(this.filtros()).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const enlace = document.createElement('a');
        enlace.href = url;
        enlace.download = 'proyeccion-recursos.xlsx';
        enlace.click();
        URL.revokeObjectURL(url);
        this.exportando.set(false);
      },
      error: () => {
        this.exportando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo generar el Excel.' });
      },
    });
  }
}
