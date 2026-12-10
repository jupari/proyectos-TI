import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../../environments/environment';
import { TareaDetalle, TareaEscritura } from '../../tareas/data/tareas.model';
import {
  ConfiguracionTablero,
  FiltrosTablero,
  MoverTarjetaCuerpo,
  RegistroTrabajo,
  RegistroTrabajoCuerpo,
  Tarjeta,
  TableroTarjetas,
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
}
