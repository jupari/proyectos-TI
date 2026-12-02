import { Injectable } from '@angular/core';

import { ApiService } from '../../../core/api/api.service';
import { Cliente, ClienteProducto, Producto, ProductoEscritura } from '../../../core/models';

@Injectable({ providedIn: 'root' })
export class ProductosService extends ApiService<Producto> {
  protected readonly recurso = 'productos';

  crearProducto(cuerpo: ProductoEscritura) {
    return this.crear(cuerpo as unknown as Partial<Producto>);
  }

  actualizarProducto(id: string, cuerpo: ProductoEscritura) {
    return this.actualizar(id, cuerpo as unknown as Partial<Producto>);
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
