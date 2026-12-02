import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../../environments/environment';
import { ApiService } from '../../../core/api/api.service';
import {
  Cliente,
  ClienteProducto,
  HistoriaHoras,
  Producto,
  ProductoEscritura,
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
