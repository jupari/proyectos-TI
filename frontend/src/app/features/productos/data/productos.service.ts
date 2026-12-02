import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../../environments/environment';
import { ApiService } from '../../../core/api/api.service';
import {
  Acceso,
  Cliente,
  ClienteProducto,
  ContactoProducto,
  Documentacion,
  HistoriaHoras,
  Instalacion,
  Producto,
  ProductoEscritura,
  Repositorio,
  ResumenAlertasAccesos,
  VersionProducto,
} from '../../../core/models';

@Injectable({ providedIn: 'root' })
export class ProductosService extends ApiService<Producto> {
  protected readonly recurso = 'productos';

  crearProducto(cuerpo: ProductoEscritura) {
    return this.crear(cuerpo as unknown as Partial<Producto>);
  }

  actualizarProducto(id: string, cuerpo: ProductoEscritura) {
    return this.actualizar(id, cuerpo as unknown as Partial<Producto>);
  }

  historiaHoras(id: string): Observable<HistoriaHoras> {
    return this.accionGet<HistoriaHoras>(id, 'historia-horas');
  }

  documentacion(id: string): Observable<Documentacion> {
    return this.accionGet<Documentacion>(id, 'documentacion');
  }

  /** Plantilla en Markdown con los datos del producto ya puestos. */
  plantilla(id: string, tipo: string): Observable<Blob> {
    return this.http.get(`${environment.apiBaseUrl}/productos/${id}/plantillas-documento/${tipo}/`, {
      responseType: 'blob',
    });
  }

  exportarHistoriaHoras(id: string): Observable<Blob> {
    return this.http.get(`${environment.apiBaseUrl}/productos/${id}/historia-horas/exportar/`, {
      responseType: 'blob',
    });
  }
}

@Injectable({ providedIn: 'root' })
export class ClientesService extends ApiService<Cliente> {
  protected readonly recurso = 'clientes';
}

@Injectable({ providedIn: 'root' })
export class ClientesProductoService extends ApiService<ClienteProducto> {
  protected readonly recurso = 'clientes-producto';
}

export interface DatosDocumentoProducto {
  producto: string;
  tipo: string;
  titulo: string;
  descripcion?: string;
  enlace?: string;
  archivo?: File | null;
}

/** No extiende `ApiService`: la subida va como `multipart/form-data` con archivo. */
@Injectable({ providedIn: 'root' })
export class DocumentosProductoService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiBaseUrl}/documentos-producto/`;

  crear(datos: DatosDocumentoProducto): Observable<unknown> {
    const formulario = new FormData();
    formulario.append('producto', datos.producto);
    formulario.append('tipo', datos.tipo);
    formulario.append('titulo', datos.titulo);
    formulario.append('descripcion', datos.descripcion ?? '');
    if (datos.enlace) formulario.append('enlace', datos.enlace);
    if (datos.archivo) formulario.append('archivo', datos.archivo);
    return this.http.post(this.base, formulario);
  }

  nuevaVersion(id: string, archivo: File): Observable<unknown> {
    const formulario = new FormData();
    formulario.append('archivo', archivo);
    return this.http.post(`${this.base}${id}/nueva-version/`, formulario);
  }

  actualizar(id: string, cuerpo: { titulo?: string; descripcion?: string; enlace?: string }) {
    return this.http.patch(`${this.base}${id}/`, cuerpo);
  }

  marcarRevisado(id: string): Observable<unknown> {
    return this.http.post(`${this.base}${id}/marcar-revisado/`, {});
  }

  eliminar(id: string): Observable<void> {
    return this.http.delete<void>(`${this.base}${id}/`);
  }

  /** La descarga siempre pasa por el endpoint autenticado, nunca por un enlace al disco. */
  descargar(id: string): Observable<Blob> {
    return this.http.get(`${this.base}${id}/descargar/`, { responseType: 'blob' });
  }
}

@Injectable({ providedIn: 'root' })
export class RepositoriosService extends ApiService<Repositorio> {
  protected readonly recurso = 'repositorios';
}

@Injectable({ providedIn: 'root' })
export class VersionesProductoService extends ApiService<VersionProducto> {
  protected readonly recurso = 'versiones-producto';
}

@Injectable({ providedIn: 'root' })
export class InstalacionesService extends ApiService<Instalacion> {
  protected readonly recurso = 'instalaciones';
}

@Injectable({ providedIn: 'root' })
export class ContactosProductoService extends ApiService<ContactoProducto> {
  protected readonly recurso = 'contactos-producto';
}

@Injectable({ providedIn: 'root' })
export class AccesosService extends ApiService<Acceso> {
  protected readonly recurso = 'accesos';

  alertas(): Observable<ResumenAlertasAccesos> {
    return this.http.get<ResumenAlertasAccesos>(`${environment.apiBaseUrl}/accesos/alertas/`);
  }
}
