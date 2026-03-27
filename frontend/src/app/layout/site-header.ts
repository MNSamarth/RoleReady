import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { HlmSidebarImports } from '@app/ui/sidebar';
import { HlmSeparatorImports } from '@app/ui/separator';

@Component({
  selector: 'app-site-header',
  imports: [HlmSidebarImports, HlmSeparatorImports],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header
      class="fixed inset-x-0 top-0 z-50"
      style="height: var(--header-height);"
    >
      <div class="w-full h-full shadow-md" style="background: var(--brand-gradient);">
        <div class="px-6 h-full flex items-center">
          <button hlmSidebarTrigger aria-label="Toggle sidebar"></button>
          <hlm-separator orientation="vertical" class="mr-2 data-[orientation=vertical]:h-4" />

          <div class="flex items-center gap-3">
            <div class="w-8 h-8 bg-white/95 rounded-md flex items-center justify-center shadow-sm">
              <span class="text-primary font-bold text-sm">RR</span>
            </div>
            <span class="text-white text-lg font-semibold tracking-wide">
              {{ pageTitle() }}
            </span>
          </div>
        </div>
      </div>
    </header>
  `,
})
export class SiteHeader {
  readonly pageTitle = input('');
}
