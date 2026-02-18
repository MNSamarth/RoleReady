import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { NgIcon, provideIcons } from '@ng-icons/core';
import { lucideBuilding2 } from '@ng-icons/lucide';
import { HlmSidebarImports } from '@app/ui/sidebar';
import { NavMain } from './nav-main';
import { NavUser } from './nav-user';
import { NAV_ITEMS } from './nav.config';
import { ORG_CONFIG } from './org.config';

@Component({
  selector: 'app-sidebar',
  imports: [HlmSidebarImports, NgIcon, NavMain, NavUser],
  providers: [provideIcons({ lucideBuilding2 })],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div hlmSidebarWrapper class="flex-col">
      <ng-content select="[header]" />
      <div class="flex flex-1">
        <hlm-sidebar
          sidebarContainerClass="top-(--header-height) h-[calc(100svh-var(--header-height))]"
        >
          <hlm-sidebar-header>
            <ul hlmSidebarMenu>
              <li hlmSidebarMenuItem>
                <div class="flex items-center gap-2 p-2">
                  <img
                    [src]="org.logoUrl"
                    [alt]="org.name"
                    class="size-8 rounded-lg object-cover"
                  />
                  <span class="truncate text-sm font-medium">{{ org.name }}</span>
                </div>
              </li>
            </ul>
          </hlm-sidebar-header>

          <hlm-sidebar-content>
            <app-nav-main [items]="navItems" />
          </hlm-sidebar-content>

          <hlm-sidebar-footer>
            <app-nav-user
              [userName]="userName()"
              [userEmail]="userEmail()"
              (signOutClicked)="signOutClicked.emit()"
            />
          </hlm-sidebar-footer>
        </hlm-sidebar>
        <ng-content />
      </div>
    </div>
  `,
})
export class AppSidebar {
  readonly org = ORG_CONFIG;
  readonly navItems = NAV_ITEMS;
  readonly userName = input.required<string>();
  readonly userEmail = input.required<string>();
  readonly signOutClicked = output<void>();
}
