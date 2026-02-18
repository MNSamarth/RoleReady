import { inject } from '@angular/core';
import { type CanActivateFn, Router } from '@angular/router';
import { AuthFacade } from '../services/auth.facade';

/**
 * Protects guest-only routes (login, etc.).
 * Ensures AuthFacade is initialized, then redirects authenticated
 * users to /dashboard so they don't see the login form unnecessarily.
 */
export const guestGuard: CanActivateFn = async () => {
  const authFacade = inject(AuthFacade);
  const router = inject(Router);

  await authFacade.ensureInitialized();

  if (authFacade.user()) {
    return router.createUrlTree(['/dashboard']);
  }

  return true;
};
