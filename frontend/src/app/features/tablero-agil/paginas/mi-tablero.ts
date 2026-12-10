import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { MiTrabajo } from '../../../core/models';
import { EstadoVacio } from '../../../shared/ui/estado-vacio/estado-vacio';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { TableroService } from '../../tablero/data/tablero.service';
import { TableroAgil } from '../tablero/tablero';

/** «Mi tablero»: entrada por defecto del recurso. Elige uno de sus proyectos (el que más tareas
 * abiertas tiene sale primero) y trabaja sobre su tablero, mostrando solo sus tareas. */
@Component({
  selector: 'app-mi-tablero',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [EstadoVacio, FormsModule, RouterLink, Select, TableroAgil],
  template: `
    <div class="flex flex-col gap-4">
      <header class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 class="text-xl font-bold text-neutro-900">Mi tablero</h1>
          <p class="text-sm text-neutro-600">
            Cree actividades y registre el tiempo que dedica a cada una.
          </p>
        </div>
        @if (opciones().length > 1) {
          <div class="w-72">
            <app-select
              etiqueta="Proyecto"
              [opciones]="opciones()"
              [ngModel]="proyecto()"
              (ngModelChange)="proyecto.set($event)"
              name="proyecto"
            />
          </div>
        }
      </header>

      @if (cargando()) {
        <p class="py-10 text-center text-sm text-neutro-500" role="status">Cargando…</p>
      } @else if (error()) {
        <p class="rounded-panel border border-peligro/30 bg-peligro/5 p-4 text-sm text-peligro" role="alert">
          No se pudieron cargar sus proyectos.
        </p>
      } @else if (proyecto(); as id) {
        <app-tablero-agil [proyectoId]="id" [soloMiasInicial]="true" />
      } @else {
        <app-estado-vacio mensaje="Todavía no tiene tareas asignadas en ningún proyecto." />
        <p class="text-center text-sm text-neutro-600">
          Abra un proyecto donde esté asignado y use
          <a routerLink="/proyectos" class="font-medium text-primario-700 hover:underline">Tablero de trabajo</a>
          para crear su primera actividad.
        </p>
      }
    </div>
  `,
})
export class MiTablero {
  private readonly servicio = inject(TableroService);

  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly datos = signal<MiTrabajo | null>(null);
  protected readonly proyecto = signal<string | null>(null);

  protected readonly opciones = computed<OpcionSelect[]>(() => {
    const porId = new Map<string, { etiqueta: string; total: number }>();
    for (const t of this.datos()?.tareas ?? []) {
      const actual = porId.get(t.proyecto_id);
      porId.set(t.proyecto_id, {
        etiqueta: `${t.proyecto_codigo} — ${t.proyecto_nombre}`,
        total: (actual?.total ?? 0) + 1,
      });
    }
    return [...porId.entries()]
      .sort((a, b) => b[1].total - a[1].total || a[1].etiqueta.localeCompare(b[1].etiqueta, 'es'))
      .map(([valor, { etiqueta, total }]) => ({ valor, etiqueta: `${etiqueta} (${total})` }));
  });

  constructor() {
    this.servicio.miTrabajo().subscribe({
      next: (datos) => {
        this.datos.set(datos);
        this.proyecto.set((this.opciones()[0]?.valor as string | undefined) ?? null);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }
}
