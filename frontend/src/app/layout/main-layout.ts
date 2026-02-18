import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { Router, RouterOutlet } from '@angular/router';
import { HlmSidebarImports } from '@app/ui/sidebar';
import { AuthFacade } from '../services/auth.facade';
import { AppSidebar } from './app-sidebar';
import { SiteHeader } from './site-header';

/**
 * Root layout for all authenticated routes.
 *
 * AuthFacade is a root singleton — no `providers` needed here.
 * The authGuard guarantees that `ensureInitialized()` has already
 * resolved before this component renders, so `isLoading` is kept
 * only as a defensive fallback.
 */
@Component({
  selector: 'app-main-layout',
  imports: [RouterOutlet, HlmSidebarImports, AppSidebar, SiteHeader],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: {
    class: 'block [--header-height:--spacing(14)]',
  },
  template: `
    @if (isLoading()) {
      <div class="flex min-h-svh items-center justify-center">
        <p role="status" aria-live="polite" class="text-sm text-muted-foreground">Loading...</p>
      </div>
    } @else {
      <app-sidebar [userName]="userName()" [userEmail]="userEmail()" (signOutClicked)="onSignOut()">
        <app-site-header header pageTitle="Role-Ready" />
        <main hlmSidebarInset>
          <div class="flex flex-1 flex-col p-4">
            <router-outlet />
          </div>
        </main>
      </app-sidebar>
    }
  `,
})
export class MainLayoutComponent {
  private readonly authFacade = inject(AuthFacade);
  private readonly router = inject(Router);

  protected readonly isLoading = this.authFacade.isLoading;
  protected readonly user = this.authFacade.user;
  protected readonly userName = computed(
    () => (this.user()?.user_metadata?.['full_name'] as string) ?? 'User',
  );
  protected readonly userEmail = computed(() => this.user()?.email ?? '');

  protected async onSignOut(): Promise<void> {
    await this.authFacade.signOut();
    await this.router.navigate(['/login']);
  }
}
