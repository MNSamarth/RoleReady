import { ChangeDetectionStrategy, Component } from '@angular/core';
import { NgIcon, provideIcons } from '@ng-icons/core';
import { lucidePlay } from '@ng-icons/lucide';
import { HlmCardImports } from '@app/ui/card';
import { HlmIconImports } from '@app/ui/icon';

// TODO: Replace hardcoded videos with dynamically generated training content fetched per-project from the backend.
const PLACEHOLDER_VIDEOS = [
  {
    videoId: 'dQw4w9WgXcQ',
    title: 'Company Onboarding',
    description: 'An introduction to our organization, culture, and key workflows.',
  },
  {
    videoId: 'jNQXAC9IVRw',
    title: 'Development Environment Setup',
    description: 'Step-by-step guide to configuring your local development environment.',
  },
  {
    videoId: '9bZkp7q19f0',
    title: 'Code Review Best Practices',
    description: 'How we approach code reviews, PR conventions, and collaboration.',
  },
] as const;

@Component({
  selector: 'app-video-player',
  imports: [NgIcon, HlmCardImports, HlmIconImports],
  providers: [provideIcons({ lucidePlay })],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-5xl space-y-8">
      <header>
        <h1 class="text-2xl font-bold tracking-tight">Training</h1>
        <p class="text-sm text-muted-foreground">
          Training videos generated from your project information.
        </p>
      </header>

      <div class="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        @for (video of videos; track video.videoId) {
          <hlm-card class="pt-0">
            <a
              [href]="'https://www.youtube.com/watch?v=' + video.videoId"
              target="_blank"
              rel="noopener noreferrer"
              class="group relative block"
            >
              <img
                [src]="'https://img.youtube.com/vi/' + video.videoId + '/hqdefault.jpg'"
                [alt]="video.title"
                class="aspect-video w-full object-cover brightness-90 transition-all group-hover:brightness-100"
              />
              <div
                class="absolute inset-0 flex items-center justify-center opacity-80 transition-opacity group-hover:opacity-100"
              >
                <div
                  class="flex size-12 items-center justify-center rounded-full bg-black/60 text-white"
                >
                  <ng-icon name="lucidePlay" class="text-lg" />
                </div>
              </div>
            </a>
            <div hlmCardHeader>
              <h3 hlmCardTitle>{{ video.title }}</h3>
              <p hlmCardDescription>{{ video.description }}</p>
            </div>
          </hlm-card>
        }
      </div>
    </div>
  `,
})
export class VideoPlayer {
  protected readonly videos = PLACEHOLDER_VIDEOS;
}
