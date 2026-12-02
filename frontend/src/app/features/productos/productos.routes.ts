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
    path: ':id/editar',
    loadComponent: () => import('./formulario/formulario').then((m) => m.FormularioProducto),
    canActivate: [permisoGuard('productos.editar')],
  },
  {
    path: ':id',
    loadComponent: () => import('./detalle/detalle').then((m) => m.DetalleProducto),
  },
];
