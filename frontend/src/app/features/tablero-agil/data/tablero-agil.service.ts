import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../../environments/environment';
import { RespuestaPaginada } from '../../../core/models';
import { TareaDetalle, TareaEscritura } from '../../tareas/data/tareas.model';
import {
  Backlog,
  BurndownSprint,
  CambioTablero,
  ComentarioTarea,
  CronometroActivo,
  ConfiguracionTablero,
  FiltrosTablero,
  FlujoAcumulado,
  ItemActividad,
  MoverTarjetaCuerpo,
  RegistroTrabajo,
  RegistroTrabajoCuerpo,
  ResultadoCierre,
  Sprint,
  SprintEntrada,
  Tarjeta,
  TableroTarjetas,
  TiempoCiclo,
  TiempoMedido,
  TiempoTrabajado,
  Velocidad,
} from './tablero-agil.model';

/** API del tablero ágil (`docs/plan/fase-17`): tarjetas por columna, mover tarjetas,
 * crear actividades y registrar tiempo. */
@Injectable({ providedIn: 'root' })
export class TableroAgilService {
  private readonly http = inject(HttpClient);
  private readonly base = environment.apiBaseUrl;

  configuracion(proyecto: string): Observable<ConfiguracionTablero> {
    return this.http.get<ConfiguracionTablero>(`${this.base}/proyectos/${proyecto}/tablero/`);
  }

  tarjetas(proyecto: string, filtros: FiltrosTablero = {}): Observable<TableroTarjetas> {
    const params: Record<string, string> = {};
    for (const [clave, valor] of Object.entries(filtros)) {
      if (valor !== null && valor !== undefined && valor !== '' && valor !== false) {
        params[clave] = String(valor);
      }
    }
    return this.http.get<TableroTarjetas>(`${this.base}/proyectos/${proyecto}/tablero/tarjetas/`, {
      params,
    });
  }

  mover(tarea: string, cuerpo: MoverTarjetaCuerpo): Observable<Tarjeta> {
    return this.http.post<Tarjeta>(`${this.base}/tareas/${tarea}/mover/`, cuerpo);
  }

  crearActividad(cuerpo: TareaEscritura): Observable<TareaDetalle> {
    return this.http.post<TareaDetalle>(`${this.base}/tareas/`, cuerpo);
  }

  registrarTiempo(cuerpo: RegistroTrabajoCuerpo): Observable<RegistroTrabajo> {
    return this.http.post<RegistroTrabajo>(`${this.base}/registros-trabajo/`, cuerpo);
  }

  // --- Scrum: backlog y sprints (fase 7) ---

  backlog(proyecto: string): Observable<Backlog> {
    return this.http.get<Backlog>(`${this.base}/proyectos/${proyecto}/backlog/`);
  }

  cambiarTipoTablero(proyecto: string, tipo: 'SCRUM' | 'KANBAN'): Observable<ConfiguracionTablero> {
    return this.http.put<ConfiguracionTablero>(`${this.base}/proyectos/${proyecto}/tablero/`, { tipo });
  }

  configurarTablero(proyecto: string, cuerpo: CambioTablero): Observable<ConfiguracionTablero> {
    return this.http.put<ConfiguracionTablero>(`${this.base}/proyectos/${proyecto}/tablero/`, cuerpo);
  }

  burndown(sprint: string): Observable<BurndownSprint> {
    return this.http.get<BurndownSprint>(`${this.base}/sprints/${sprint}/burndown/`);
  }

  tiempoTrabajado(
    proyecto: string,
    filtro: { desde: string; hasta: string; recurso?: string },
  ): Observable<TiempoTrabajado> {
    const params: Record<string, string> = { desde: filtro.desde, hasta: filtro.hasta };
    if (filtro.recurso) params['recurso'] = filtro.recurso;
    return this.http.get<TiempoTrabajado>(`${this.base}/proyectos/${proyecto}/tiempo-trabajado/`, { params });
  }

  velocidad(proyecto: string): Observable<Velocidad> {
    return this.http.get<Velocidad>(`${this.base}/proyectos/${proyecto}/velocidad/`);
  }

  flujoAcumulado(proyecto: string, dias: number): Observable<FlujoAcumulado> {
    return this.http.get<FlujoAcumulado>(`${this.base}/proyectos/${proyecto}/flujo-acumulado/`, {
      params: { dias },
    });
  }

  tiempoCiclo(proyecto: string, dias: number): Observable<TiempoCiclo> {
    return this.http.get<TiempoCiclo>(`${this.base}/proyectos/${proyecto}/tiempo-ciclo/`, {
      params: { dias },
    });
  }

  cronometro(): Observable<{ cronometro: CronometroActivo | null }> {
    return this.http.get<{ cronometro: CronometroActivo | null }>(`${this.base}/cronometro/`);
  }

  iniciarCronometro(tarea: string): Observable<{ cronometro: CronometroActivo }> {
    return this.http.post<{ cronometro: CronometroActivo }>(`${this.base}/cronometro/`, { tarea });
  }

  detenerCronometro(): Observable<TiempoMedido> {
    return this.http.post<TiempoMedido>(`${this.base}/cronometro/detener/`, {});
  }

  descartarCronometro(): Observable<void> {
    return this.http.delete<void>(`${this.base}/cronometro/`);
  }

  crearSprint(proyecto: string, cuerpo: SprintEntrada): Observable<Sprint> {
    return this.http.post<Sprint>(`${this.base}/proyectos/${proyecto}/sprints/`, cuerpo);
  }

  editarSprint(id: string, cuerpo: Partial<SprintEntrada>): Observable<Sprint> {
    return this.http.patch<Sprint>(`${this.base}/sprints/${id}/`, cuerpo);
  }

  eliminarSprint(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/sprints/${id}/`);
  }

  iniciarSprint(id: string): Observable<Sprint> {
    return this.http.post<Sprint>(`${this.base}/sprints/${id}/iniciar/`, {});
  }

  /** `destino`: sprint al que pasa lo no terminado; `null` lo devuelve al backlog. */
  cerrarSprint(id: string, destino: string | null): Observable<ResultadoCierre> {
    return this.http.post<ResultadoCierre>(`${this.base}/sprints/${id}/cerrar/`, { destino });
  }

  /** Pasa tareas a un sprint, o al backlog si `sprint` es `null`. */
  asignarASprint(proyecto: string, tareas: string[], sprint: string | null): Observable<{ asignadas: number }> {
    return this.http.post<{ asignadas: number }>(`${this.base}/proyectos/${proyecto}/sprints/asignar/`, {
      tareas,
      sprint,
    });
  }

  reordenar(proyecto: string, tareas: string[]): Observable<{ ordenadas: number }> {
    return this.http.post<{ ordenadas: number }>(`${this.base}/proyectos/${proyecto}/backlog/reordenar/`, {
      tareas,
    });
  }

  comentarios(tarea: string): Observable<ComentarioTarea[]> {
    return this.http.get<ComentarioTarea[]>(`${this.base}/tareas/${tarea}/comentarios/`);
  }

  crearComentario(tarea: string, texto: string): Observable<ComentarioTarea> {
    return this.http.post<ComentarioTarea>(`${this.base}/tareas/${tarea}/comentarios/`, { texto });
  }

  editarComentario(tarea: string, id: string, texto: string): Observable<ComentarioTarea> {
    return this.http.patch<ComentarioTarea>(`${this.base}/tareas/${tarea}/comentarios/${id}/`, { texto });
  }

  eliminarComentario(tarea: string, id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/tareas/${tarea}/comentarios/${id}/`);
  }

  actividad(tarea: string): Observable<ItemActividad[]> {
    return this.http.get<ItemActividad[]>(`${this.base}/tareas/${tarea}/actividad/`);
  }

  /** Tiempo registrado por el usuario entre dos fechas (ambas incluidas), para la hoja de tiempos. */
  trabajosDelRango(desde: string, hasta: string): Observable<RespuestaPaginada<RegistroTrabajo>> {
    return this.http.get<RespuestaPaginada<RegistroTrabajo>>(`${this.base}/registros-trabajo/`, {
      params: { mis_registros: true, fecha__gte: desde, fecha__lte: hasta, page_size: 200 },
    });
  }

  cambiarTrabajo(id: string, horas: number): Observable<RegistroTrabajo> {
    return this.http.patch<RegistroTrabajo>(`${this.base}/registros-trabajo/${id}/`, { horas });
  }

  eliminarTrabajo(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}/registros-trabajo/${id}/`);
  }

  /** Envía a aprobación el tiempo abierto del usuario entre dos fechas. */
  enviarTrabajos(desde: string, hasta: string): Observable<{ enviados: number }> {
    return this.http.post<{ enviados: number }>(`${this.base}/registros-trabajo/enviar/`, { desde, hasta });
  }
}
