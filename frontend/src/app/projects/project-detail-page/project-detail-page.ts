import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  OnInit,
  signal,
} from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { NgIcon, provideIcons } from '@ng-icons/core';
import {
  lucideArrowLeft,
  lucideBadgeCheck,
  lucideCircleAlert,
  lucideExternalLink,
  lucideSettings,
  lucideX,
} from '@ng-icons/lucide';
import { HlmAlertImports } from '@app/ui/alert';
import { HlmBadgeImports } from '@app/ui/badge';
import { HlmButtonImports } from '@app/ui/button';
import { HlmCardImports } from '@app/ui/card';
import { HlmDialogImports } from '@app/ui/dialog';
import { HlmIconImports } from '@app/ui/icon';
import { HlmItemImports } from '@app/ui/item';
import { HlmSkeletonImports } from '@app/ui/skeleton';
import { HlmSpinnerImports } from '@app/ui/spinner';
import { ProjectFacade } from '../../services/project.facade';
import { OrganizationFacade } from '../../services/organization.facade';
import { InfographicFacade } from '../../services/infographic.facade';

@Component({
  selector: 'app-project-detail-page',
  imports: [
    RouterLink,
    NgIcon,
    HlmAlertImports,
    HlmBadgeImports,
    HlmButtonImports,
    HlmCardImports,
    HlmDialogImports,
    HlmIconImports,
    HlmItemImports,
    HlmSkeletonImports,
    HlmSpinnerImports,
  ],
  providers: [
    provideIcons({
      lucideArrowLeft,
      lucideBadgeCheck,
      lucideCircleAlert,
      lucideExternalLink,
      lucideSettings,
      lucideX,
    }),
    InfographicFacade,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-4xl space-y-8">
      <header class="mb-3">
        <div class="mb-4 flex items-center justify-between -ml-2">
          <a hlmBtn variant="ghost" size="sm" [routerLink]="projectsLink()">
            <ng-icon name="lucideArrowLeft" />
            Back to projects
          </a>
          @if (isAdmin() && project()) {
            <a hlmBtn variant="outline" size="sm" [routerLink]="['settings']">
              <ng-icon name="lucideSettings" />
              Settings
            </a>
          }
        </div>
        @if (project(); as proj) {
          <div class="space-y-2">
            <h1 class="text-2xl font-bold tracking-tight">{{ proj.projectName }}</h1>
              @if (hasIntegrations()) {
              <div class="flex flex-wrap items-center gap-1.5">
                @if (proj.githubLink) {
                  <a
                    hlmBadge
                    [href]="proj.githubLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900"
                  >
                    <ng-icon name="lucideBadgeCheck" />
                    GitHub
                  </a>
                }
                @if (proj.jiraLink) {
                  <a
                    hlmBadge
                    [href]="proj.jiraLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900"
                  >
                    <ng-icon name="lucideBadgeCheck" />
                    Jira
                  </a>
                }
                @if (proj.confluenceLink) {
                  <a
                    hlmBadge
                    [href]="proj.confluenceLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="bg-emerald-50 text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-950 dark:text-emerald-300 dark:hover:bg-emerald-900"
                  >
                    <ng-icon name="lucideBadgeCheck" />
                    Confluence
                  </a>
                }
              </div>
            }

            @if (proj.projectDescription) {
              <p class="text-sm text-muted-foreground">{{ proj.projectDescription }}</p>
            }
            <time class="block text-xs text-muted-foreground" [attr.datetime]="proj.createdAt">
              Created {{ formatDate(proj.createdAt) }}
            </time>
          </div>
        }
      </header>

      <hr />

      @if (isLoading()) {
        <!-- Skeleton: header -->
        <div class="space-y-2" role="status" aria-label="Loading project">
          <hlm-skeleton class="h-8 w-64" />
          <hlm-skeleton class="h-4 w-96" />
          <div class="flex gap-1.5 pt-1">
            <hlm-skeleton class="h-5 w-20 rounded-full" />
            <hlm-skeleton class="h-5 w-16 rounded-full" />
          </div>
        </div>
        <!-- Skeleton: details card -->
        <section hlmCard>
          <div hlmCardHeader>
            <hlm-skeleton class="h-5 w-20" />
          </div>
          <div hlmCardContent class="space-y-3">
            <div class="flex gap-2">
              <hlm-skeleton class="h-4 w-24" />
              <hlm-skeleton class="h-4 w-32" />
            </div>
            <div class="flex gap-2">
              <hlm-skeleton class="h-4 w-24" />
              <hlm-skeleton class="h-4 w-32" />
            </div>
          </div>
        </section>
      } @else if (!project()) {
        <div hlmAlert variant="destructive">
          <ng-icon hlm hlmAlertIcon name="lucideCircleAlert" />
          <p hlmAlertDescription>Project not found.</p>
        </div>
      } @else {
        <!-- Infographic -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Infographic</h2>
                <p hlmCardDescription>AI-generated visual summary of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            @if (infographicFacade.isLoading()) {
              <div class="flex gap-4">
                <div class="w-56 shrink-0 space-y-2">
                  <hlm-skeleton class="aspect-square w-full rounded-sm" />
                  <hlm-skeleton class="h-4 w-24" />
                  <hlm-skeleton class="h-3 w-full" />
                </div>
              </div>
            } @else if (infographicFacade.isGenerating()) {
              <div class="flex items-center gap-2 text-sm text-muted-foreground py-4">
                <hlm-spinner class="text-sm" />
                Generating infographic... This may take a moment.
              </div>
            } @else if (infographicFacade.infographic(); as info) {
              <div class="flex flex-wrap gap-4">
                @if (info.imageUrl) {
                  <hlm-dialog>
                    <button
                      hlmDialogTrigger
                      hlmItem
                      variant="outline"
                      class="w-56 shrink-0 cursor-pointer hover:bg-accent/50"
                    >
                      <div hlmItemHeader>
                        <img
                          [src]="info.imageUrl"
                          alt="Project infographic"
                          class="aspect-square w-full rounded-sm object-cover"
                        />
                      </div>
                      <div hlmItemContent>
                        <div hlmItemTitle>{{ formatDate(info.createdAt) }}</div>
                        <p hlmItemDescription>TODO: description</p>
                      </div>
                    </button>
                    <ng-template hlmDialogPortal>
                      <div hlmDialogContent class="sm:max-w-2xl p-2">
                        <button
                          hlmBtn
                          variant="ghost"
                          size="icon-sm"
                          class="absolute end-2 top-2 z-10"
                          hlmDialogClose
                        >
                          <span class="sr-only">Close</span>
                          <ng-icon name="lucideX" />
                        </button>
                        <img
                          [src]="info.imageUrl"
                          alt="Project infographic"
                          class="w-full rounded-md"
                        />
                      </div>
                    </ng-template>
                  </hlm-dialog>
                }
              </div>
              @if (info.infographicText) {
                <details class="mt-4">
                  <summary class="cursor-pointer text-sm font-medium">Text outline</summary>
                  <div class="prose prose-sm max-w-none dark:prose-invert mt-2">
                    <p class="whitespace-pre-line">{{ info.infographicText }}</p>
                  </div>
                </details>
              }
            } @else {
              <div class="space-y-3 py-2">
                <p class="text-sm text-muted-foreground">
                  No infographic has been generated for this project yet.
                </p>
              </div>
            }

            @if (infographicError()) {
              <div hlmAlert variant="destructive" class="mt-4">
                <ng-icon hlm hlmAlertIcon name="lucideCircleAlert" />
                <p hlmAlertDescription>{{ infographicError() }}</p>
              </div>
            }
          </div>
        </section>

        <!-- Audio -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Audio</h2>
                <p hlmCardDescription>AI-generated audio overview of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            <div class="space-y-3 py-2">
              <p class="text-sm text-muted-foreground">
                TODO: No audio has been generated for this project yet.
              </p>
            </div>
          </div>
        </section>

        <!-- Slide -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Slide</h2>
                <p hlmCardDescription>AI-generated slide overview of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            <div class="space-y-3 py-2">
              <p class="text-sm text-muted-foreground">
                TODO: No slide has been generated for this project yet.
              </p>

            </div>
          </div>
        </section>

        <!-- Wiki -->
        <section hlmCard>
          <div hlmCardHeader>
            <div class="flex items-center justify-between">
              <div>
                <h2 hlmCardTitle>Slide</h2>
                <p hlmCardDescription>AI-generated slide overview of this project.</p>
              </div>
            </div>
          </div>
          <div hlmCardContent>
            <div class="space-y-3 py-2">
              <p class="text-sm text-muted-foreground">
                TODO: No slide has been generated for this project yet.
              </p>

            </div>
          </div>
        </section>
      }
    </div>
  `,
})
export class ProjectDetailPage implements OnInit {
  private readonly projectFacade = inject(ProjectFacade);
  private readonly orgFacade = inject(OrganizationFacade);
  protected readonly infographicFacade = inject(InfographicFacade);
  private readonly route = inject(ActivatedRoute);

  protected readonly isLoading = signal(true);
  protected readonly isAdmin = computed(() => this.orgFacade.isAdmin());
  protected readonly projectsLink = computed(() => `/${this.orgFacade.activeOrgSlug()}/projects`);
  protected readonly infographicError = signal<string | null>(null);

  protected readonly project = computed(() => {
    const projectId = this.route.snapshot.paramMap.get('projectId');
    return this.projectFacade.projects().find((p) => p.id === projectId) ?? null;
  });

  protected readonly hasIntegrations = computed(() => {
    const proj = this.project();
    if (!proj) return false;
    return !!(proj.githubLink || proj.jiraLink || proj.confluenceLink);
  });

  async ngOnInit(): Promise<void> {
    const error = await this.projectFacade.loadProjects();
    this.isLoading.set(false);

    if (error) {
      console.error('[ProjectDetailPage] loadProjects failed:', error);
      return;
    }

    const proj = this.project();
    if (proj) {
      const loadError = await this.infographicFacade.loadInfographic(proj.id);
      if (loadError) {
        this.infographicError.set(loadError.message);
      }
    }
  }

  protected formatDate(iso: string): string {
    return new Date(iso).toLocaleDateString();
  }
}
