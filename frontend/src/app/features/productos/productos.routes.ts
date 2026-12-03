import { Routes } from '@angular/router';

import { permisoGuard } from '../../core/guards/permiso.guard';

export const productosRoutes: Routes = [
  {
    path: '',
    loadComponent: () => import('./lista/lista').then((m) => m.ListaProductos),
  },
  {
    path: 'nuevo',
    loadComponent: () => import('./formulario/formulario').then((m) => m.FormularioProducto),
    canActivate: [permisoGuard('productos.crear')],
  },
  {
    // Antes de `:id`: de lo contrario «clientes» se leería como el id de un producto.
    path: 'clientes',
    loadComponent: () => import('./clientes/clientes').then((m) => m.ClientesProductos),
  },
  {
    path: ':id/editar',
    loadComponent: () => import('./formulario/formulario').then((m) => m.FormularioProducto),
    canActivate: [permisoGuard('productos.editar')],
  },
  {
    path: ':id',
    loadComponent: () => import('./detalle/detalle').then((m) => m.DetalleProducto),
  },
];
