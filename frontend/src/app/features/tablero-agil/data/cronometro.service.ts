import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, map, tap } from 'rxjs';

import { CronometroActivo, TiempoMedido } from './tablero-agil.model';
import { TableroAgilService } from './tablero-agil.service';

/** El cronómetro del usuario, compartido por todas las pantallas del tablero. El servidor guarda
 * cuándo empezó; aquí solo se cuenta el tiempo transcurrido en pantalla, con la hora del servidor
 * como referencia para no depender del reloj del equipo. */
@Injectable({ providedIn: 'root' })
export class CronometroService {
  private readonly api = inject(TableroAgilService);

  readonly activo = signal<CronometroActivo | null>(null);
  readonly cargado = signal(false);
  private readonly reloj = signal(Date.now());
  /** Diferencia entre la hora del servidor y la del equipo, medida al recibir el cronómetro. */
  private desfase = 0;
  private temporizador: ReturnType<typeof setInterval> | null = null;

  /** Segundos que lleva en marcha, actualizado cada segundo mientras haya un cronómetro. */
  readonly segundos = computed(() => {
    const a = this.activo();
    if (!a) return 0;
    return Math.max(Math.floor((this.reloj() + this.desfase - Date.parse(a.iniciado_en)) / 1000), 0);
  });

  /** Consulta al servidor si hay un cronómetro en marcha (solo la primera vez, salvo `forzar`). */
  cargar(forzar = false): void {
    if (this.cargado() && !forzar) return;
    this.api.cronometro().subscribe({
      next: (r) => {
        this.cargado.set(true);
        this.fijar(r.cronometro);
      },
      error: () => this.cargado.set(true),
    });
  }

  iniciar(tarea: string): Observable<CronometroActivo> {
    return this.api.iniciarCronometro(tarea).pipe(
      map((r) => r.cronometro),
      tap((c) => this.fijar(c)),
    );
  }

  detener(): Observable<TiempoMedido> {
    return this.api.detenerCronometro().pipe(tap(() => this.fijar(null)));
  }

  descartar(): Observable<void> {
    return this.api.descartarCronometro().pipe(tap(() => this.fijar(null)));
  }

  private fijar(cronometro: CronometroActivo | null): void {
    this.activo.set(cronometro);
    if (cronometro) {
      this.desfase = Date.parse(cronometro.ahora) - Date.now();
      this.reloj.set(Date.now());
      this.temporizador ??= setInterval(() => this.reloj.set(Date.now()), 1000);
    } else if (this.temporizador) {
      clearInterval(this.temporizador);
      this.temporizador = null;
    }
  }
}
