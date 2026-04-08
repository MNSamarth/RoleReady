import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { NgIcon, provideIcons } from '@ng-icons/core';
import {
  lucideFolder,
  lucideHome,
  lucideLayoutDashboard,
  lucidePlay,
  lucideSettings,
  lucideTrophy,
} from '@ng-icons/lucide';
import { HlmSidebarImports } from '@app/ui/sidebar';
import type { NavItem } from './nav.config';

@Component({
  selector: 'app-nav-main',
  imports: [HlmSidebarImports, NgIcon, RouterLink, RouterLinkActive],
  providers: [
    provideIcons({
      lucideFolder,
      lucideHome,
      lucideLayoutDashboard,
      lucidePlay,
      lucideSettings,
      lucideTrophy,
    }),
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <hlm-sidebar-group>
      <div hlmSidebarGroupLabel>Navigation</div>
      <ul hlmSidebarMenu>
        @for (item of items(); track item.url) {
          <li hlmSidebarMenuItem>
            <a
              hlmSidebarMenuButton
              [routerLink]="item.url"
              routerLinkActive
              #rla="routerLinkActive"
              [routerLinkActiveOptions]="item.url === '/' ? { exact: true } : { exact: false }"
              [isActive]="rla.isActive"
            >
              <ng-icon [name]="item.icon" />
              <span>{{ item.title }}</span>
            </a>
          </li>
        }
      </ul>
    </hlm-sidebar-group>
  `,
})
export class NavMain {
  readonly items = input.required<readonly NavItem[]>();
}
