import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { map } from 'rxjs';

import { ProyectosService } from '../../proyectos/data/proyectos.service';
import { TableroAgil } from '../tablero/tablero';

/** `/proyectos/:id/tablero`: el tablero de trabajo del equipo para un proyecto. */
@Component({
  selector: 'app-proyecto-tablero',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, TableroAgil],
  template: `
    <div class="flex flex-col gap-4">
      <header class="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <a [routerLink]="['/proyectos', proyectoId()]" class="text-xs font-medium text-primario-700 hover:underline">
            ← Volver al proyecto
          </a>
          <h1 class="text-xl font-bold text-neutro-900">
            Tablero de trabajo
            @if (titulo()) {
              <span class="font-normal text-neutro-500">· {{ titulo() }}</span>
            }
          </h1>
        </div>
      </header>
      <app-tablero-agil [proyectoId]="proyectoId()" />
    </div>
  `,
})
export class ProyectoTablero {
  private readonly ruta = inject(ActivatedRoute);
  private readonly proyectos = inject(ProyectosService);

  protected readonly proyectoId = toSignal(this.ruta.paramMap.pipe(map((p) => p.get('id') ?? '')), {
    initialValue: this.ruta.snapshot.paramMap.get('id') ?? '',
  });
  protected readonly titulo = signal('');

  constructor() {
    this.proyectos.obtenerDetalle(this.proyectoId()).subscribe({
      next: (proyecto) => this.titulo.set(`${proyecto.codigo} — ${proyecto.nombre}`),
      error: () => this.titulo.set(''),
    });
  }
}
