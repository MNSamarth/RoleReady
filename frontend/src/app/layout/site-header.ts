import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { HlmSidebarImports } from '@app/ui/sidebar';
import { HlmSeparatorImports } from '@app/ui/separator';

@Component({
  selector: 'app-site-header',
  imports: [HlmSidebarImports, HlmSeparatorImports],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="bg-background sticky top-0 z-50 flex w-full items-center border-b">
      <div class="flex h-(--header-height) w-full items-center gap-2 px-4">
        <button hlmSidebarTrigger aria-label="Toggle sidebar"></button>
        <hlm-separator orientation="vertical" class="mr-2 data-[orientation=vertical]:h-4" />
        <h1 class="text-sm font-medium">{{ pageTitle() }}</h1>
      </div>
    </header>
  `,
})
export class SiteHeader {
  readonly pageTitle = input('');
}
