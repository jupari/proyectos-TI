import { Routes } from '@angular/router';

import { environment } from '../environments/environment';
import { autenticadoGuard } from './core/guards/autenticado.guard';
import { cambioClaveGuard } from './core/guards/cambio-clave.guard';
import { inicioGuard } from './core/guards/inicio.guard';
import { permisoGuard } from './core/guards/permiso.guard';
import { CambiarClave } from './features/auth/cambiar-clave';
import { GoogleCallback } from './features/auth/google-callback';
import { Login } from './features/auth/login';
import { Perfil } from './features/auth/perfil';
import { RecuperarClave } from './features/auth/recuperar-clave';
import { RestablecerClave } from './features/auth/restablecer-clave';
import { Pagina403 } from './features/comun/pagina-403';
import { Pagina404 } from './features/comun/pagina-404';
import { Shell } from './layout/shell';
import { Catalogo } from './shared/ui/catalogo/catalogo';

export const routes: Routes = [
  { path: 'auth/login', component: Login },
  { path: 'auth/google/callback', component: GoogleCallback },
  { path: 'auth/cambiar-clave', component: CambiarClave, canActivate: [autenticadoGuard] },
  { path: 'auth/recuperar', component: RecuperarClave },
  { path: 'auth/restablecer', component: RestablecerClave },
  { path: '403', component: Pagina403 },

  ...(!environment.production
    ? [{ path: 'dev/catalogo', component: Catalogo }]
    : []),

  {
    path: '',
    component: Shell,
    canActivate: [autenticadoGuard, cambioClaveGuard],
    canActivateChild: [cambioClaveGuard],
    children: [
      { path: '', pathMatch: 'full', canActivate: [inicioGuard], children: [] },
      {
        path: 'tablero',
        loadChildren: () => import('./features/tablero/tablero.routes').then((m) => m.tableroRoutes),
      },
      {
        path: 'mi-trabajo',
        loadComponent: () =>
          import('./features/tablero/mi-trabajo/mi-trabajo').then((m) => m.MiTrabajoPagina),
      },
      {
        path: 'mi-tablero',
        loadComponent: () =>
          import('./features/tablero-agil/paginas/mi-tablero').then((m) => m.MiTablero),
      },
      {
        path: 'proyectos',
        loadChildren: () => import('./features/proyectos/proyectos.routes').then((m) => m.proyectosRoutes),
      },
      {
        path: 'productos',
        loadChildren: () => import('./features/productos/productos.routes').then((m) => m.productosRoutes),
        canActivate: [permisoGuard('productos.ver')],
      },
      {
        path: 'tareas',
        loadChildren: () => import('./features/tareas/tareas.routes').then((m) => m.tareasRoutes),
      },
      {
        path: 'ejecucion',
        loadChildren: () => import('./features/ejecucion/ejecucion.routes').then((m) => m.ejecucionRoutes),
      },
      {
        path: 'seguimientos',
        loadChildren: () =>
          import('./features/seguimientos/seguimientos.routes').then((m) => m.seguimientosRoutes),
      },
      {
        path: 'recursos',
        loadChildren: () => import('./features/recursos/recursos.routes').then((m) => m.recursosRoutes),
        canActivate: [permisoGuard('recursos.ver')],
      },
      {
        path: 'admin/usuarios',
        loadComponent: () => import('./features/admin/usuarios/usuarios').then((m) => m.Usuarios),
        canActivate: [permisoGuard('admin.usuarios')],
      },
      {
        path: 'admin/roles',
        loadComponent: () => import('./features/admin/roles/roles').then((m) => m.Roles),
        canActivate: [permisoGuard('admin.roles')],
      },
      {
        path: 'admin/catalogos',
        loadComponent: () =>
          import('./features/admin/catalogos/catalogos').then((m) => m.Catalogos),
        canActivate: [permisoGuard('catalogos.crear')],
      },
      {
        path: 'admin/integraciones',
        loadComponent: () =>
          import('./features/admin/integraciones/integraciones').then((m) => m.Integraciones),
        canActivate: [permisoGuard('admin.integraciones')],
      },
      { path: 'perfil', component: Perfil },
    ],
  },

  { path: '**', component: Pagina404 },
];
