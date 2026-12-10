import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

import { AuthService } from '../auth/auth.service';

/** Pantalla de inicio según el rol: quien solo es RECURSO entra a «Mi tablero» (crear
 * actividades y registrar horas); el resto, al tablero de gestión. */
export const inicioGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const gestiona = ['ADMIN', 'PMO', 'LIDER', 'CONSULTA'].some((rol) => auth.tieneRol(rol));
  return router.createUrlTree([auth.tieneRol('RECURSO') && !gestiona ? '/mi-tablero' : '/tablero']);
};
