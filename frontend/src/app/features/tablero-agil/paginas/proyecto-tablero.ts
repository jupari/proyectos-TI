import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { map } from 'rxjs';

import { AuthService } from '../../../core/auth/auth.service';
import { ConfirmacionService } from '../../../core/ui/confirmacion.service';
import { ToastService } from '../../../core/ui/toast.service';
import { ProyectosService } from '../../proyectos/data/proyectos.service';
import { BacklogTablero } from '../backlog/backlog';
import { ConfigurarTablero } from '../configurar/configurar';
import { ConfiguracionTablero } from '../data/tablero-agil.model';
import { TableroAgilService } from '../data/tablero-agil.service';
import { MetricasTablero } from '../metricas/metricas';
import { TableroAgil } from '../tablero/tablero';
import { mensajeDeError } from '../tablero-agil.utils';

type Vista = 'tablero' | 'backlog' | 'metricas';

/** `/proyectos/:id/tablero`: el tablero de trabajo del equipo. En Scrum suma la pestaña Backlog
 * para planificar los sprints. */
@Component({
  selector: 'app-proyecto-tablero',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [BacklogTablero, ConfigurarTablero, MetricasTablero, RouterLink, TableroAgil],
  template: `
    <div class="flex flex-col gap-4">
      <header class="flex flex-wrap items-end justify-between gap-3">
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
        @if (config(); as c) {
          @if (puedeGestionar()) {
            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                class="rounded-md border border-neutro-200 px-3 py-1.5 text-sm font-medium text-neutro-700 hover:bg-neutro-50"
                (click)="configurando.set(true)"
              >
                Configurar tablero
              </button>
              <button
                type="button"
                class="rounded-md border border-neutro-200 px-3 py-1.5 text-sm font-medium text-neutro-700 hover:bg-neutro-50 disabled:opacity-50"
                [disabled]="cambiandoTipo()"
                (click)="cambiarTipo(c)"
              >
                {{ c.tipo === 'SCRUM' ? 'Cambiar a Kanban' : 'Cambiar a Scrum' }}
              </button>
            </div>
          }
        }
      </header>

      @if (config()) {
        <div class="flex gap-1 border-b border-neutro-200" role="tablist">
          @for (opcion of vistas(); track opcion.valor) {
            <button
              type="button"
              role="tab"
              class="border-b-2 px-4 py-2 text-sm font-medium"
              [class]="vista() === opcion.valor ? 'border-primario-600 text-primario-700' : 'border-transparent text-neutro-500 hover:text-neutro-700'"
              [attr.aria-selected]="vista() === opcion.valor"
              (click)="vista.set(opcion.valor)"
            >
              {{ opcion.etiqueta }}
            </button>
          }
        </div>
      }

      <app-configurar-tablero
        [abierto]="configurando()"
        [proyectoId]="proyectoId()"
        [config]="config()"
        (cerrar)="configurando.set(false)"
        (guardado)="alConfigurar($event)"
      />

      @for (clave of [claveTablero()]; track clave) {
        @if (esScrum() && vista() === 'backlog') {
          <app-backlog-tablero [proyectoId]="proyectoId()" [puedeGestionar]="puedeGestionar()" />
        } @else if (vista() === 'metricas') {
          <app-metricas-tablero [proyectoId]="proyectoId()" [esScrum]="esScrum()" />
        } @else {
          <app-tablero-agil [proyectoId]="proyectoId()" />
        }
      }
    </div>
  `,
})
export class ProyectoTablero {
  private readonly ruta = inject(ActivatedRoute);
  private readonly proyectos = inject(ProyectosService);
  private readonly servicio = inject(TableroAgilService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);


  protected readonly proyectoId = toSignal(this.ruta.paramMap.pipe(map((p) => p.get('id') ?? '')), {
    initialValue: this.ruta.snapshot.paramMap.get('id') ?? '',
  });
  protected readonly titulo = signal('');
  protected readonly config = signal<ConfiguracionTablero | null>(null);
  protected readonly vista = signal<Vista>('tablero');
  protected readonly cambiandoTipo = signal(false);
  protected readonly configurando = signal(false);
  /** Cambia al cambiar el tipo de tablero para que el tablero se arme de nuevo. */
  protected readonly claveTablero = signal(0);

  protected readonly esScrum = computed(() => this.config()?.tipo === 'SCRUM');
  /** El Backlog solo existe en Scrum; las métricas sirven para los dos tipos de tablero. */
  protected readonly vistas = computed<{ valor: Vista; etiqueta: string }[]>(() => [
    { valor: 'tablero', etiqueta: 'Tablero' },
    ...(this.esScrum() ? [{ valor: 'backlog' as Vista, etiqueta: 'Backlog' }] : []),
    { valor: 'metricas', etiqueta: 'Métricas' },
  ]);
  protected readonly puedeGestionar = computed(() => {
    if (this.auth.tieneRol('ADMIN') || this.auth.tieneRol('PMO')) return true;
    return (
      this.auth.tieneRol('LIDER') &&
      (this.auth.usuario()?.proyectos_liderados ?? []).some((p) => p.id === this.proyectoId())
    );
  });

  constructor() {
    this.proyectos.obtenerDetalle(this.proyectoId()).subscribe({
      next: (proyecto) => this.titulo.set(`${proyecto.codigo} — ${proyecto.nombre}`),
      error: () => this.titulo.set(''),
    });
    this.servicio.configuracion(this.proyectoId()).subscribe({ next: (c) => this.config.set(c) });
  }

  protected alConfigurar(config: ConfiguracionTablero): void {
    this.config.set(config);
    this.configurando.set(false);
    this.claveTablero.update((n) => n + 1);
  }

  protected async cambiarTipo(actual: ConfiguracionTablero): Promise<void> {
    const nuevo = actual.tipo === 'SCRUM' ? 'KANBAN' : 'SCRUM';
    const confirmado = await this.confirmacion.confirmar({
      titulo: nuevo === 'SCRUM' ? 'Cambiar a Scrum' : 'Cambiar a Kanban',
      mensaje:
        nuevo === 'SCRUM'
          ? 'El tablero mostrará solo el sprint en curso y podrá planificar sprints desde el Backlog.'
          : 'El tablero mostrará todas las tareas del proyecto. Los sprints creados se conservan.',
      textoConfirmar: 'Cambiar',
    });
    if (!confirmado) return;
    this.cambiandoTipo.set(true);
    this.servicio.cambiarTipoTablero(this.proyectoId(), nuevo).subscribe({
      next: (config) => {
        this.cambiandoTipo.set(false);
        this.config.set(config);
        this.vista.set('tablero');
        this.claveTablero.update((n) => n + 1);
        this.toast.mostrar({ tipo: 'exito', mensaje: `Tablero ${nuevo === 'SCRUM' ? 'Scrum' : 'Kanban'}.` });
      },
      error: (respuesta) => {
        this.cambiandoTipo.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: mensajeDeError(respuesta, 'No se pudo cambiar el tipo de tablero.') });
      },
    });
  }
}
